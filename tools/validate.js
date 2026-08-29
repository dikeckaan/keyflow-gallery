'use strict';
/**
 * Gelen akislari dogrular. CI'da her PR'da calisiyor.
 *
 * NEDEN SIKI: galeri, insanlarin BASKASININ yazdigi otomasyonu kendi
 * telefonuna kurdugu yer. Bozuk bir akis en iyi ihtimalle calismaz; kotu
 * niyetli olani ise root kabugu calistirir. Dogrulayici, incelemeyi yapan
 * insanin gozunden kacabilecekleri yakalamak icin var - ozellikle root ve
 * betik iceren akislari GORUNUR kilmak icin.
 */

const fs = require('fs');
const path = require('path');
const { risks } = require('./keyflow');

const FLOWS = path.join(__dirname, '..', 'flows');

// Uygulamanin tanidigi adim turleri. Listede olmayan bir tur, eski surumlerde
// sessizce atlanir - yani akis yarim calisir. Onu burada durdurmak daha iyi.
const STEP_TYPES = new Set([
  'HOME','BACK','RECENTS','NOTIFICATIONS','QUICK_SETTINGS','POWER_DIALOG',
  'LOCK_SCREEN','SCREENSHOT','LAUNCH_APP','LAUNCH_ACTIVITY','MEDIA_PLAY_PAUSE',
  'MEDIA_NEXT','MEDIA_PREV','VOLUME_UP','VOLUME_DOWN','VOLUME_SET','MUTE',
  'NOTIFY','BEEP','COPY_TO_CLIPBOARD','OPEN_URL','WAIT','SET_VAR','IF','ELSE',
  'END_IF','REPEAT','END_REPEAT','BREAK','CONTINUE','TRY','CATCH','END_TRY',
  'SCRIPT','STOP','READ_BATTERY','READ_HOUR','READ_MINUTE','READ_FOREGROUND_APP',
  'READ_NETWORK','READ_CLIPBOARD','READ_UPTIME','CLAIM_BOOT_ONCE',
  'ROOT_KEYEVENT','ROOT_SHELL','ROOT_FORCE_STOP','ROOT_REBOOT',
]);

const TRIGGER_TYPES = new Set([
  'MANUAL','BOOT','KEY','TIME','APP_FOREGROUND','POWER','BATTERY_BELOW',
  'HEADSET','SCREEN','NETWORK','BLUETOOTH',
]);

const OPENS = { IF: 'END_IF', REPEAT: 'END_REPEAT', TRY: 'END_TRY' };
const CLOSES = { END_IF: 'IF', END_REPEAT: 'REPEAT', END_TRY: 'TRY' };

function checkBlocks(steps, err) {
  const stack = [];
  steps.forEach((s, i) => {
    if (OPENS[s.type]) stack.push({ type: s.type, i });
    else if (CLOSES[s.type]) {
      const top = stack.pop();
      if (!top || top.type !== CLOSES[s.type]) {
        err(`adim ${i}: sahipsiz ${s.type}`);
      }
    }
  });
  // Kapanissiz IF gecerli (koruma bicimi); kapanissiz REPEAT ve TRY degil.
  for (const open of stack) {
    if (open.type !== 'IF') {
      err(`adim ${open.i}: ${open.type} kapatilmamis (${OPENS[open.type]} eksik)`);
    }
  }
}

function validateFile(file) {
  const errors = [];
  const err = (m) => errors.push(m);
  let doc;
  try {
    doc = JSON.parse(fs.readFileSync(file, 'utf8'));
  } catch (e) {
    return [`gecersiz JSON: ${e.message}`];
  }

  if (!doc.title || typeof doc.title.en !== 'string' || !doc.title.en.trim()) {
    err('title.en zorunlu (Ingilizce baslik)');
  }
  if (!doc.description || typeof doc.description.en !== 'string') {
    err('description.en zorunlu');
  }
  if (!doc.author || !/^[A-Za-z0-9-]{1,39}$/.test(doc.author)) {
    err('author GitHub kullanici adi olmali');
  }
  if (!Array.isArray(doc.tags) || doc.tags.length === 0) {
    err('en az bir tag gerekli');
  }
  const flow = doc.flow;
  if (!flow || !Array.isArray(flow.steps)) {
    err('flow.steps dizisi zorunlu');
    return errors;
  }
  if (flow.steps.length === 0) err('akis bos');
  if (flow.steps.length > 200) err('akis 200 adimi asamaz');

  flow.steps.forEach((s, i) => {
    if (!STEP_TYPES.has(s.type)) err(`adim ${i}: taninmayan tur "${s.type}"`);
    if (s.params && typeof s.params !== 'object') err(`adim ${i}: params nesne olmali`);
  });
  (flow.triggers || []).forEach((t, i) => {
    if (!TRIGGER_TYPES.has(t.type)) err(`tetikleyici ${i}: taninmayan tur "${t.type}"`);
  });
  checkBlocks(flow.steps, err);

  // Akis KAPALI gelmeli: uygulama zaten ice aktarirken kapatiyor ama galeride
  // "enabled": true birakmak, katkida bulunanin niyetini yanlis gosterir.
  if (flow.enabled === true) err('flow.enabled true olmamali; ice aktarilan akislar kapali gelir');

  const r = risks(flow);
  if (r.root && !doc.warnRoot) {
    err('root adimi var: dosyada "warnRoot": true olmali (galeride uyari gosterilecek)');
  }
  if (r.script && !doc.warnScript) {
    err('Lua betigi var: dosyada "warnScript": true olmali');
  }
  return errors;
}

function main() {
  const files = fs.readdirSync(FLOWS).filter((f) => f.endsWith('.json')).sort();
  if (files.length === 0) {
    console.error('flows/ bos');
    process.exit(1);
  }
  let bad = 0;
  for (const f of files) {
    const errs = validateFile(path.join(FLOWS, f));
    if (errs.length) {
      bad++;
      console.error(`\n✗ ${f}`);
      errs.forEach((e) => console.error(`   ${e}`));
    } else {
      const doc = JSON.parse(fs.readFileSync(path.join(FLOWS, f), 'utf8'));
      const r = risks(doc.flow);
      const flags = [r.root ? 'ROOT' : null, r.script ? 'BETIK' : null].filter(Boolean);
      console.log(`✓ ${f}${flags.length ? '  [' + flags.join(' ') + ']' : ''}`);
    }
  }
  console.log(`\n${files.length} akis, ${bad} hatali`);
  process.exit(bad ? 1 : 0);
}

if (require.main === module) main();
module.exports = { validateFile };
