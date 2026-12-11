"""`manage.py seed_demo`: monta una demo completa para probar el juego y el Maestro de Juego.

Crea, con los datos de game/demo/content.py y los dibujos de game/demo/maps.py:

- El mundo: la península de Eldoria con cuatro reinos, diez lugares con caminos entre ellos, tres
  ciudades con su plano (tabernas, forja, castillo con estancias, muelles, faro, mercado, templo…),
  nueve mapas y once ilustraciones dibujados aquí mismo.
- 25 objetos (armas, armaduras, escudos, equipo, consumibles y tesoros), 9 tiendas y 4 escenarios.
- Tres cuentas: `demo_jugador` (español), `demo_player` (inglés) y `demo_autor` (grupo con permisos
  para el Taller del autor).
- Siete partidas en situaciones distintas (recién empezada, en combate, de compras, herido, moribundo,
  en inglés, dentro del castillo), algunas con turnos ya jugados.

Todo pasa por el ORM y las mismas validaciones que el taller (`full_clean`), y las partidas y los
turnos por los mismos servicios que la web (`NewCampaignForm`, `submit_turn`, `submit_action`): vale
igual con SQLite que con PostgreSQL. Se puede ejecutar varias veces: actualiza lo que ya existe y no
duplica nada. Guía completa: docs/demo.md.
"""
from __future__ import annotations

import random
import secrets
import uuid

from allauth.account.models import EmailAddress
from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import ProtectedError, Q, RestrictedError

from engine.actions import Intent
from engine.dice import RandomDice
from game.demo import content as C
from game.demo import maps
from game.forms import NewCampaignForm
from game.models import Campaign, InventoryItem
from game.services import get_game_master, spawn_foe, state_error, submit_action, submit_turn
from narrator.fake import FakeGameMaster
from world.images import process_world_image
from world.models import Asset, Item, Place, Route, Scenario, Shop, ShopItem

ITEM_ICONS = settings.BASE_DIR / 'static' / 'imgs' / 'items'


def upsert(model, lookup: dict, fields: dict):
    """Crea o actualiza una fila y la valida como el taller (`full_clean`) antes de guardarla."""
    obj = model.objects.filter(**lookup).first() or model(**lookup)
    for name, value in fields.items():
        setattr(obj, name, value)
    try:
        obj.full_clean()
    except ValidationError as error:
        raise CommandError(f'{model.__name__} {lookup}: {error.message_dict}') from error
    obj.save()
    return obj


def has_file(asset: Asset) -> bool:
    """¿Tiene imagen y está en el disco? (Una base de datos copiada sin la carpeta `media` no la tiene.)"""
    return bool(asset.file) and asset.file.storage.exists(asset.file.name)


def demo_titles() -> set[str]:
    return ({title for title, _how in C.MAPS.values()} | set(C.ILLUSTRATIONS.values())
            | {title for title, _file in C.ICONS.values()})


class Command(BaseCommand):
    help = ('Crea o actualiza una demo completa: mundo con mapas, objetos, tiendas, escenarios, cuentas de prueba '
            'y partidas con turnos. Se puede repetir sin duplicar nada. Guía: docs/demo.md.')

    def add_arguments(self, parser):
        parser.add_argument('--yes', action='store_true',
                            help='Necesario con DEBUG=False: confirma que quieres la demo en esta base de datos.')
        parser.add_argument('--password',
                            help='Contraseña para las cuentas de la demo (si no, se inventa una al crearlas).')
        parser.add_argument('--with-ai', action='store_true',
                            help='Juega los turnos de texto con el Maestro de Juego configurado (Ollama) en vez '
                                 'del falso.')
        parser.add_argument('--redraw', action='store_true', help='Vuelve a dibujar los mapas y las ilustraciones.')
        parser.add_argument('--reset', action='store_true',
                            help='Borra todas las partidas de las cuentas de la demo y las crea de nuevo.')
        parser.add_argument('--no-campaigns', action='store_true',
                            help='Solo el mundo y las cuentas, sin partidas.')
        parser.add_argument('--remove', action='store_true',
                            help='Borra todo lo de la demo (cuentas, partidas, mundo e imágenes) y nada más.')

    def handle(self, *args, **options):
        if not settings.DEBUG and not options['yes']:
            raise CommandError('Con DEBUG=False la demo pide confirmación: añade --yes si de verdad la quieres en '
                               'esta base de datos.')
        if options['remove']:
            self.remove()
            return
        with transaction.atomic():
            world = self.build_world(redraw=options['redraw'])
        with transaction.atomic():
            users, passwords = self.build_accounts(options['password'])
        campaigns = [] if options['no_campaigns'] else self.build_campaigns(users, options)
        self.report(world, users, passwords, campaigns)

    # ------------------------------------------------------------------ Mundo
    def image(self, title: str, kind: str, draw, redraw: bool) -> Asset:
        """La imagen con ese título; se dibuja si no tiene archivo o si se pide `--redraw`."""
        asset = Asset.objects.filter(title=title, kind=kind).first() or Asset(title=title, kind=kind)
        asset.credit = 'Demo: dibujada por manage.py seed_demo (game/demo/maps.py)'
        if redraw or not has_file(asset):
            old = asset.file.name if asset.file else None
            webp = process_world_image(ContentFile(draw(), name='demo.png'))
            asset.file.save(webp.name, webp, save=False)
            if old and old != asset.file.name:
                storage, name = asset.file.storage, old
                transaction.on_commit(lambda: storage.delete(name))
        asset.full_clean()
        asset.save()
        return asset

    def icon(self, title: str, filename: str) -> Asset:
        asset = Asset.objects.filter(title=title, kind=Asset.Kind.ITEM).first() or Asset(title=title,
                                                                                          kind=Asset.Kind.ITEM)
        asset.credit = 'Icono del prototipo (static/imgs/items)'
        if not has_file(asset):
            with (ITEM_ICONS / filename).open('rb') as handle:
                webp = process_world_image(ContentFile(handle.read(), name=filename))
            asset.file.save(webp.name, webp, save=False)
        asset.full_clean()
        asset.save()
        return asset

    def build_world(self, *, redraw: bool) -> dict[str, int]:
        self.stdout.write('Imágenes…')
        map_assets = {key: self.image(title, Asset.Kind.MAP, lambda key=key: maps.draw_map(key), redraw)
                      for key, (title, _how) in C.MAPS.items()}
        pictures = {key: self.image(title, Asset.Kind.ILLUSTRATION, lambda key=key: maps.illustration(key), redraw)
                    for key, title in C.ILLUSTRATIONS.items()}
        icons = {key: self.icon(title, filename) for key, (title, filename) in C.ICONS.items()}

        self.stdout.write('Lugares, caminos, objetos, tiendas y escenarios…')
        places: dict[str, Place] = {}
        for spec in C.PLACES:
            parent = places.get(spec['parent'])
            places[spec['slug']] = upsert(Place, {'slug': spec['slug']}, {
                'kind': spec['kind'], 'parent': parent, 'order': spec.get('order', 0),
                'map': map_assets.get(spec.get('map')), 'image': pictures.get(spec.get('image')),
                'entry_minutes': spec.get('entry', 5),
                **self.zone(spec, parent),
                **{field: spec[field] for field in ('name', 'name_en', 'description', 'description_en')},
            })
        for origin, destination, minutes in (*C.ROUTES, *C.DOORS):
            a, b = places[origin], places[destination]
            existing = Route.objects.filter(Q(origin=a, destination=b) | Q(origin=b, destination=a)).first()
            lookup = {'pk': existing.pk} if existing else {'origin': a, 'destination': b}
            upsert(Route, lookup, {'origin': a, 'destination': b, 'minutes': minutes})

        for slug, name, name_en, kind, base, value, icon, description, description_en in C.ITEMS:
            upsert(Item, {'slug': slug}, {'name': name, 'name_en': name_en, 'kind': kind, 'base': base,
                                          'value': value, 'image': icons[icon], 'description': description,
                                          'description_en': description_en})
        catalog = Item.objects.in_bulk(field_name='slug')
        for slug, place, buys, name, name_en, description, description_en, stock in C.SHOPS:
            shop = upsert(Shop, {'slug': slug}, {'place': places[place], 'buys': buys, 'name': name,
                                                 'name_en': name_en, 'description': description,
                                                 'description_en': description_en})
            for item_slug, price, units in stock:
                if item_slug not in catalog:
                    raise CommandError(f'La tienda {slug} vende «{item_slug}», que no está en el catálogo.')
                upsert(ShopItem, {'shop': shop, 'item': catalog[item_slug]}, {'price': price, 'stock': units})
            shop.stock.exclude(item__slug__in=[row[0] for row in stock]).delete()  # lo que ya no vende
        for slug, start, name, name_en, description, description_en in C.SCENARIOS:
            upsert(Scenario, {'slug': slug}, {'start': places[start], 'name': name, 'name_en': name_en,
                                              'description': description, 'description_en': description_en})
        self.check_exits(places)
        return {'imágenes': len(map_assets) + len(pictures) + len(icons), 'lugares': len(places),
                'caminos': len(C.ROUTES) + len(C.DOORS), 'objetos': len(C.ITEMS), 'tiendas': len(C.SHOPS),
                'escenarios': len(C.SCENARIOS)}

    @staticmethod
    def zone(spec: dict, parent: Place | None) -> dict[str, float | None]:
        """La zona del lugar en el mapa de fuera: la de un plano, la de su símbolo en el mapa del reino
        o la del reino en la península. Sin zona, los cuatro campos vacíos."""
        area = None
        if spec['slug'] in C.ZONES:
            area = C.ZONES[spec['slug']]
        elif spec.get('marker'):
            (x, y), kind = C.MARKERS[spec['slug']]
            kingdom = next(key for key in C.KINGDOM_VIEWS if parent.slug == f'{C.PREFIX}reino_{key}')
            area = maps.kingdom_view(kingdom).zone(x, y, *C.MARKER_ZONE[kind])
        elif spec.get('kingdom'):
            area = C.KINGDOM_ZONES[spec['kingdom']]
        keys = ('area_x', 'area_y', 'area_w', 'area_h')
        return dict(zip(keys, area or (None,) * 4, strict=True))

    @staticmethod
    def check_exits(places: dict[str, Place]) -> None:
        """Cada lugar donde se puede estar tiene alguna salida: si no, un héroe se quedaría atrapado."""
        stuck = [slug for slug, place in places.items() if not place.is_container and not place.exits()]
        if stuck:
            raise CommandError(f'Lugares de la demo sin ninguna salida: {", ".join(stuck)}')

    # ----------------------------------------------------------------- Cuentas
    def build_accounts(self, password: str | None):
        User = get_user_model()
        group, _ = Group.objects.get_or_create(name=C.AUTHOR_GROUP)
        wanted = [tuple(perm.split('.')) for perm in C.AUTHOR_PERMISSIONS]
        perms = Permission.objects.filter(
            Q(*[Q(content_type__app_label=app, codename=codename) for app, codename in wanted], _connector=Q.OR))
        if perms.count() != len(wanted):
            raise CommandError('Faltan permisos para el grupo de autores: ¿están aplicadas las migraciones?')
        group.permissions.set(perms)

        users, passwords = {}, {}
        for username, language, author in C.ACCOUNTS:
            email = f'{username}@{C.EMAIL_DOMAIN}'
            user = User.objects.filter(username=username).first()
            created = user is None
            if created:
                user = User(username=username, email=email)
            user.email, user.language, user.is_active = email, language, True
            if created or password:
                passwords[username] = password or secrets.token_urlsafe(9)
                user.set_password(passwords[username])
            user.save()
            EmailAddress.objects.filter(user=user).exclude(email=email).delete()
            EmailAddress.objects.update_or_create(user=user, email=email, defaults={'verified': True, 'primary': True})
            if author:
                user.groups.add(group)
            users[username] = user
        return users, passwords

    # ---------------------------------------------------------------- Partidas
    def build_campaigns(self, users, options) -> list[tuple[Campaign, list[str]]]:
        owners = [users[username] for username, _language, _author in C.ACCOUNTS]
        if options['reset']:
            deleted = Campaign.objects.filter(owner__in=owners).delete()[1].get('game.Campaign', 0)
            self.stdout.write(f'Borradas {deleted} partidas de las cuentas de la demo.')
        gm = get_game_master() if options['with_ai'] else FakeGameMaster()
        result = []
        for index, spec in enumerate(C.CAMPAIGNS):
            owner = users[spec['owner']]
            if Campaign.objects.filter(owner=owner, title=spec['title']).exists():
                self.stdout.write(f'  · «{spec["title"]}» ya existe (usa --reset para crearla de nuevo).')
                continue
            self.stdout.write(f'  · Partida «{spec["title"]}»…')
            result.append(self.play(spec, owner, gm, random.Random(maps.stable_seed('campaign', index))))
        return result

    def play(self, spec: dict, owner, gm, rng: random.Random) -> tuple[Campaign, list[str]]:
        """Crea la partida como la web, la coloca en su situación y juega sus turnos. Los turnos van
        fuera de la transacción, como en la web: con --with-ai, narrar puede tardar."""
        with transaction.atomic():
            campaign = self.create(spec, owner, rng)
        notes = []
        for step in spec.get('turns', ()):
            campaign.refresh_from_db()
            if step[0] == 'text':
                turn = submit_turn(campaign, request_id=uuid.uuid4(), text=step[1],
                                   expected_revision=campaign.revision, gm=gm, dice=RandomDice(rng))
            else:
                turn = submit_action(campaign, request_id=uuid.uuid4(), intent=Intent(step[1], **step[2]),
                                     expected_revision=campaign.revision, dice=RandomDice(rng))
            if turn.status == turn.Status.REJECTED:
                notes.append(f'turno rechazado ({turn.player_text}): {turn.rejection_reason}')
            elif turn.status != turn.Status.COMPLETE:
                notes.append(f'turno sin narrar todavía ({turn.player_text}): la página lo pedirá')
        campaign.refresh_from_db()
        return campaign, notes

    @staticmethod
    def create(spec: dict, owner, rng: random.Random) -> Campaign:
        name, race, hero_class, choices = spec['hero']
        form = NewCampaignForm({'title': spec['title'], 'name': name, 'race': race, 'hero_class': hero_class,
                                'race_choice_1': choices[0] if choices else '',
                                'race_choice_2': choices[1] if len(choices) > 1 else ''},
                               owner=owner, dice=RandomDice(rng))
        if not form.is_valid():
            raise CommandError(f'«{spec["title"]}»: {form.errors.as_text()}')
        campaign = form.save()
        start = Place.objects.get(slug=spec['place'])
        Campaign.objects.filter(pk=campaign.pk).update(scenario=spec['scenario'], place=start)
        campaign.refresh_from_db()

        hero = campaign.hero
        if 'xp' in spec:
            hero.xp = spec['xp']
        if 'money' in spec:
            hero.money = spec['money']
        if spec.get('hp') == 'third':
            hero.hp = max(1, hero.max_hp // 3)
        elif 'hp' in spec:
            hero.hp = spec['hp']
        hero.save()
        catalog = Item.objects.in_bulk([slug for slug, _units in spec.get('items', ())], field_name='slug')
        for slug, units in spec.get('items', ()):
            InventoryItem.objects.update_or_create(hero=hero, item=catalog[slug], defaults={'quantity': units})
        for monster in spec.get('foes', ()):
            spawn_foe(campaign, monster)
        if (error := state_error(campaign)) is not None:
            raise CommandError(f'«{spec["title"]}»: el motor no acepta la partida: {error}')
        return campaign

    # ----------------------------------------------------------------- Borrar
    def remove(self) -> None:
        """Borra lo de la demo y nada más. Si algo de fuera depende de ello (una partida de otro jugador
        en un lugar de la demo, un objeto de la demo en otra tienda…), no borra nada y lo dice."""
        User = get_user_model()
        usernames = [username for username, _language, _author in C.ACCOUNTS]
        titles = demo_titles()
        files = []
        try:
            with transaction.atomic():
                User.objects.filter(username__in=usernames).delete()  # con sus partidas
                Group.objects.filter(name=C.AUTHOR_GROUP).delete()
                Scenario.objects.filter(slug__in=[row[0] for row in C.SCENARIOS]).delete()
                Shop.objects.filter(slug__in=[row[0] for row in C.SHOPS]).delete()
                for spec in reversed(C.PLACES):  # de dentro afuera
                    Place.objects.filter(slug=spec['slug']).delete()
                Item.objects.filter(slug__in=[row[0] for row in C.ITEMS]).delete()
                for asset in Asset.objects.filter(title__in=titles):
                    files.append((asset.file.storage, asset.file.name))
                    asset.delete()
                for storage, name in files:
                    transaction.on_commit(lambda storage=storage, name=name: storage.delete(name))
        except (ProtectedError, RestrictedError) as error:
            objects = getattr(error, 'protected_objects', None) or getattr(error, 'restricted_objects', ())
            blockers = ', '.join(sorted({f'{obj._meta.verbose_name} «{obj}»' for obj in objects}))
            raise CommandError(f'No se ha borrado nada: hay datos de fuera de la demo que la usan ({blockers}). '
                               'Quítalos o muévelos antes.') from error
        self.stdout.write(self.style.SUCCESS(
            f'Demo borrada: cuentas, partidas, mundo y {len(files)} imágenes. Lo demás no se ha tocado.'))

    # ------------------------------------------------------------------ Informe
    def report(self, world, users, passwords, campaigns) -> None:
        out = self.stdout
        out.write(self.style.SUCCESS('Demo lista: ' + ', '.join(f'{n} {what}' for what, n in world.items()) + '.'))
        out.write('\nCuentas (se entra con el correo):')
        for username, user in users.items():
            if username in passwords:
                secret = f'contraseña: {passwords[username]}'
            else:
                secret = 'ya existía: su contraseña no cambia (usa --password para fijar una)'
            out.write(f'  {user.email}  ({user.language})  {secret}')
        if passwords:
            out.write(self.style.WARNING('  Apunta las contraseñas: no se guardan en ningún sitio y no se vuelven '
                                         'a mostrar.'))
        if campaigns:
            out.write('\nPartidas nuevas:')
            for campaign, notes in campaigns:
                hero = campaign.hero
                out.write(f'  #{campaign.pk} «{campaign.title}» ({campaign.owner.username}): {hero.name}, en '
                          f'{campaign.place.name}; PV {hero.hp}/{hero.max_hp}; {campaign.turns.count()} turnos')
                for note in notes:
                    out.write(self.style.WARNING(f'      {note}'))
        out.write('\nPara probar: entra con demo_jugador o demo_player y abre una partida; con demo_autor, el '
                  'Taller del autor en /taller/. Guía: docs/demo.md.')
