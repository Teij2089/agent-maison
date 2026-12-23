// Shadow, dessiné : une éclipse avec deux yeux. Sa lumière dit ce qu'il fait.
//
// Le cerveau de Shadow tourne sur la puce graphique de ce même téléphone. Le dessin reste donc volontairement
// léger : petite image, 30 images par seconde, et rien du tout quand il n'est pas à l'écran.

const HUMEURS = {
  //            éclat  étendue perle  tour  yeux  regard       teinte de la couronne
  repos:     { e: .85, l: .80, p: 0,   v: 0,   y: 1,   r: [0, 0],     t: [.86, .90, 1.0] },
  ecoute:    { e: 1.2, l: 1.1, p: 0,   v: 0,   y: 1.2, r: [0, .02],   t: [1.0, .80, .56] },
  reflexion: { e: .70, l: .75, p: 1,   v: 1.5, y: .8,  r: [.05, .07], t: [.82, .88, 1.0] },
  travail:   { e: .90, l: .95, p: .8,  v: .6,  y: .55, r: [0, -.05],  t: [1.0, .87, .70] },
  parole:    { e: 1.1, l: 1.0, p: 0,   v: 0,   y: 1.05, r: [0, 0],    t: [1.0, .94, .86] },
  pause:     { e: .28, l: .45, p: 0,   v: 0,   y: 0,   r: [0, -.02],  t: [.62, .68, .86] },
  absent:    { e: .12, l: .35, p: 0,   v: 0,   y: 0,   r: [0, -.02],  t: [.55, .60, .74] }
};
HUMEURS.bloque = { ...HUMEURS.repos, r: [-.06, 0], t: [1.0, .78, .55] };

const SOMMETS = 'attribute vec2 a;void main(){gl_Position=vec4(a,0.,1.);}';
const COULEURS = `precision highp float;
uniform float cote,temps,eclat,etendue,perle,angle,yeux,voix,visage,jour;uniform vec2 regard;uniform vec3 teinte;
float hasard(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float bruit(vec3 x){vec3 i=floor(x),f=fract(x);f=f*f*(3.-2.*f);
 return mix(mix(mix(hasard(i),hasard(i+vec3(1,0,0)),f.x),mix(hasard(i+vec3(0,1,0)),hasard(i+vec3(1,1,0)),f.x),f.y),
 mix(mix(hasard(i+vec3(0,0,1)),hasard(i+vec3(1,0,1)),f.x),mix(hasard(i+vec3(0,1,1)),hasard(i+vec3(1,1,1)),f.x),f.y),f.z);}
float brume(vec3 p){return .53*bruit(p)+.27*bruit(p*2.03+7.)+.13*bruit(p*4.1+3.)+.07*bruit(p*8.3);}
float pastille(vec2 p,vec2 b){vec2 q=abs(p)-vec2(0.,max(b.y-b.x,0.));return length(max(q,0.))-min(b.x,b.y);}
void main(){
 vec2 p=(gl_FragCoord.xy*2.-cote)/cote;float d=length(p);vec2 u=p/max(d,1e-3);
 const float R=.46;float bord=3./cote,h=max(d-R,0.);
 // La couronne : de grands pétales lents, des filaments fins qui partent du bord.
 float petales=brume(vec3(u*1.9,temps*.07));
 float fils=brume(vec3(u*9.,h*2.2-temps*.16));
 float portee=etendue*(.05+.30*petales*petales)*(1.+.35*voix);
 float c=exp(-h/portee)*(.30+1.05*fils*fils*1.6)*.95+exp(-h*30.)*.75;
 c*=eclat*(1.+.30*voix)*(1.-smoothstep(.62,1.,d));
 vec3 lum=teinte*c;
 // La chromosphère : un mince liseré rose, visible seulement au ras du disque.
 lum+=vec3(1.,.33,.38)*exp(-h*85.)*.55*eclat*(.35+.9*brume(vec3(u*3.,temps*.05+9.)));
 // Le « diamant » : le premier rayon qui repasse derrière la Lune. Il tourne quand Shadow réfléchit.
 vec2 q=p-vec2(cos(angle),sin(angle))*(R+.004);float dq=length(q);
 lum+=perle*vec3(1.,.93,.80)*(.0085/(dq*dq+.0014)*(1.-smoothstep(0.,.42,dq))+.9*exp(-h*20.)*(1.-smoothstep(0.,.85,dq)));
 float disque=1.-smoothstep(R-bord,R+bord,d);
 float glisse=smoothstep(R*.72,R,d);
 vec3 sol=mix(vec3(.030,.038,.070),vec3(.070,.082,.135),.5+.5*p.y/R)+teinte*eclat*glisse*glisse*.055;
 // Les yeux.
 vec2 o=p-regard-vec2(0.,.035);o.x=abs(o.x)-.125;
 float haut=.088*max(yeux,.10),oeil=pastille(o,vec2(mix(.050,.034,step(.2,yeux)),haut));
 if(yeux<.2)oeil=length(vec2(max(abs(o.x)-.042,0.),o.y+.5*o.x*o.x*9.-.01))-.010;
 float blanc=(1.-smoothstep(-bord*1.4,bord*1.4,oeil))*visage;
 sol+=teinte*visage*.10*exp(-max(oeil,0.)*22.)*eclat;
 sol=mix(sol,vec3(.97,.96,.93)*mix(.62,1.,smoothstep(.0,.5,eclat)),blanc);
 lum=1.-exp(-lum*1.35);
 lum=mix(lum,lum*vec3(1.,.70,.42),jour);
 float a=max(lum.r,max(lum.g,lum.b))*(1.-disque);
 gl_FragColor=vec4(mix(lum,sol,disque),max(a,disque));
}`;

export class Eclipse {
  constructor(canvas) {
    this.canvas = canvas;
    this.cible = HUMEURS.repos;
    this.i = { ...HUMEURS.repos, r: [...HUMEURS.repos.r], t: [...HUMEURS.repos.t] };
    this.angle = .8;
    this.voix = this.elan = 0;
    this.visage = 1;
    this.clin = 2;
    this.calme = matchMedia('(prefers-reduced-motion: reduce)');
    this.jour = matchMedia('(prefers-color-scheme: light)');
    const gl = this.gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: true, antialias: false, powerPreference: 'low-power' });
    if (!gl || !this._preparer()) { canvas.classList.add('sans-dessin'); this.gl = null; return; }
    canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); this.arreter(); });
    canvas.addEventListener('webglcontextrestored', () => { this._preparer(); this.demarrer(); });
    document.addEventListener('visibilitychange', () => this.voulu && !document.hidden && this.demarrer());
    this.jour.addEventListener('change', () => this._dessiner());
  }

  _preparer() {
    const gl = this.gl, prog = gl.createProgram();
    for (const [genre, source] of [[gl.VERTEX_SHADER, SOMMETS], [gl.FRAGMENT_SHADER, COULEURS]]) {
      const s = gl.createShader(genre);
      gl.shaderSource(s, source); gl.compileShader(s); gl.attachShader(prog, s);
    }
    gl.linkProgram(prog);
    if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return false;
    gl.useProgram(prog);
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.enableVertexAttribArray(0); gl.bindAttribLocation(prog, 0, 'a');
    gl.vertexAttribPointer(gl.getAttribLocation(prog, 'a'), 2, gl.FLOAT, false, 0, 0);
    this.u = new Proxy({}, { get: (o, n) => o[n] ??= gl.getUniformLocation(prog, n) });
    return true;
  }

  humeur(nom) { this.cible = HUMEURS[nom] || HUMEURS.repos; if (this.calme.matches && this.voulu) this._dessiner(1); }
  syllabe() { this.elan = 1; }
  portrait(oui) { this.visage = oui ? 0 : 1; if (this.voulu) this._dessiner(); }

  demarrer() {
    this.voulu = true;
    if (!this.gl || this.boucle) return;
    let avant = 0;
    const image = t => {
      if (!this.voulu || document.hidden) { this.boucle = 0; return; }
      this.boucle = requestAnimationFrame(image);
      if (t - avant < 31) return;
      const dt = Math.min((t - avant) / 1000, .1);
      avant = t;
      this._dessiner(1 - Math.exp(-dt * 5), dt);
    };
    if (this.calme.matches) this._dessiner(1); else this.boucle = requestAnimationFrame(image);
  }

  arreter() { this.voulu = false; cancelAnimationFrame(this.boucle); this.boucle = 0; }

  _dessiner(k = 0, dt = 0) {
    const { gl, u, i, cible: c } = this;
    if (!gl) return;
    const cote = Math.min(Math.round(this.canvas.clientWidth * Math.min(devicePixelRatio, 2)), 640) || 320;
    if (this.canvas.width !== cote) { this.canvas.width = this.canvas.height = cote; gl.viewport(0, 0, cote, cote); }
    for (const n of ['e', 'l', 'p', 'v', 'y']) i[n] += (c[n] - i[n]) * k;
    for (const n of ['r', 't']) i[n] = i[n].map((x, j) => x + (c[n][j] - x) * k);
    this.temps = (this.temps || 20) + dt;
    this.angle -= i.v * dt;
    this.elan *= Math.exp(-dt * 6);
    this.voix += (this.elan - this.voix) * Math.min(dt * 14, 1);
    // Un clignement bref, à intervalles irréguliers.
    if ((this.clin -= dt) < -.16) this.clin = 2.2 + Math.random() * 4.5;
    const paupiere = this.clin < 0 ? Math.abs(1 + this.clin / .08) : 1;
    const souffle = Math.sin(this.temps * 1.1) * .05;
    gl.uniform1f(u.cote, cote); gl.uniform1f(u.temps, this.temps);
    gl.uniform1f(u.eclat, i.e * (1 + souffle)); gl.uniform1f(u.etendue, i.l * (1 + souffle));
    gl.uniform1f(u.perle, i.p); gl.uniform1f(u.angle, this.angle);
    gl.uniform1f(u.yeux, i.y < .2 ? i.y : Math.max(i.y * paupiere, .21)); gl.uniform1f(u.voix, this.voix);
    gl.uniform1f(u.visage, this.visage); gl.uniform2f(u.regard, ...i.r); gl.uniform3f(u.teinte, ...i.t);
    gl.uniform1f(u.jour, this.jour.matches && !this.canvas.closest('.nuit') ? 1 : 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
}
