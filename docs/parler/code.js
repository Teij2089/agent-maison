// Le code d'accès ouvre un « salon » dans Firebase. L'adresse du salon est une empreinte lente du code :
// le code n'est ni envoyé, ni gardé sur le téléphone. Mêmes réglages que dans pont.py.
const SEL = 'shadow_chat/v1', TOURS = 310000;
export const CODE_MINIMAL = 10;

export const normaliser = code => String(code).toUpperCase().replace(/[^A-Z0-9]/g, '');

export async function salon(code) {
  const octets = t => new TextEncoder().encode(t);
  const cle = await crypto.subtle.importKey('raw', octets(normaliser(code)), 'PBKDF2', false, ['deriveBits']);
  const bits = await crypto.subtle.deriveBits({ name: 'PBKDF2', hash: 'SHA-256', salt: octets(SEL), iterations: TOURS }, cle, 256);
  return Array.from(new Uint8Array(bits), o => o.toString(16).padStart(2, '0')).join('');
}
