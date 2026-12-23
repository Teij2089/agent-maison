// Refait docs/parler/icones/ en photographiant l'éclipse. Demande Playwright et le serveur :
//   python3 -m http.server 8123 --directory docs     puis     node outils/icones.mjs
import { chromium } from 'playwright';
const navigateur = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] });
const page = await navigateur.newPage({ viewport: { width: 512, height: 512 }, colorScheme: 'dark' });
await page.goto('http://localhost:8123/parler/style.css');
for (const [nom, cote, echelle] of [['icone-512', 512, 1.3], ['icone-192', 192, 1.4], ['apple-180', 180, 1.25], ['icone-masquable-512', 512, .98]]) {
  await page.setViewportSize({ width: cote, height: cote });
  await page.setContent(`<style>body{margin:0;overflow:hidden;background:linear-gradient(#070a15,#141a33 60%,#3a3154);height:100vh}
    canvas{width:${cote * echelle}px;height:${cote * echelle}px;position:fixed;left:50%;top:50%;translate:-50% -50%}</style><div class="nuit"><canvas></canvas></div>`);
  await page.evaluate(async () => {
    const { Eclipse } = await import('http://localhost:8123/parler/eclipse.js');
    const e = new Eclipse(document.querySelector('canvas'));
    e.humeur('ecoute'); e.clin = 9; e._dessiner(1);
  });
  await page.screenshot({ path: new URL(`../docs/parler/icones/${nom}.png`, import.meta.url).pathname });
}
await navigateur.close();
