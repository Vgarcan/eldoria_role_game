// Ajustes del perfil: muestra la foto elegida antes de guardarla. El servidor la valida,
// la recorta y la recodifica igualmente; esto solo es una vista previa.
import { qs } from '../core/dom.js';

export function initAvatarPreview() {
  const field = qs('.avatar-field');
  const input = field && qs('input[type="file"]', field);
  if (!input) return;
  const name = qs('[data-avatar-name]', field);
  let url = '';

  input.addEventListener('change', () => {
    const file = input.files?.[0];
    if (name) name.textContent = file ? file.name : '';
    if (!file || !file.type.startsWith('image/')) return;
    if (url) URL.revokeObjectURL(url);
    url = URL.createObjectURL(file);
    let preview = qs('[data-avatar-preview]', field);
    if (preview.tagName !== 'IMG') { // aún no tenía foto: el blasón deja paso a la imagen
      const img = document.createElement('img');
      img.className = 'portrait portrait--lg';
      img.alt = '';
      img.dataset.avatarPreview = '';
      preview.replaceWith(img);
      preview = img;
    }
    preview.src = url;
    const remove = qs('input[name="remove_avatar"]', field);
    if (remove) remove.checked = false;
  });
}
