from django.core.management.base import BaseCommand, CommandError

from engine.bestiary import MONSTERS
from game.models import Campaign
from game.services import spawn_foe


class Command(BaseCommand):
    help = 'Añade un enemigo del bestiario a una partida (herramienta de desarrollo).'

    def add_arguments(self, parser):
        parser.add_argument('campaign_id', type=int)
        parser.add_argument('monster', choices=sorted(MONSTERS))

    def handle(self, *args, campaign_id, monster, **options):
        try:
            campaign = Campaign.objects.get(pk=campaign_id)
        except Campaign.DoesNotExist as error:
            raise CommandError(f'No existe la partida {campaign_id}') from error
        foe = spawn_foe(campaign, monster)
        self.stdout.write(self.style.SUCCESS(f'{foe.name} ({foe.ref}) añadido a «{campaign.title}»'))
