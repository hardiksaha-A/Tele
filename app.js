const $ = id => document.getElementById(id);
const el = (tag, cls, text) => Object.assign(document.createElement(tag), { className: cls || '', textContent: text || '' });
let all = [], exams = [], exam, lessons = [], subject = 'All', current;

// Each exam lists its own subjects and lesson order in courses.json
function useExam(next) {
  exam = next;
  subject = 'All';
  let order = 0;
  lessons = exam.subjects.flatMap((s, i) => s.lessons.map(id => {
    const v = all.find(o => o.id === id);
    return v && { ...v, subject: s.name, tone: 'tone' + (i % 4), order: ++order };
  })).filter(Boolean);
  write('exam', exam.id);
  $('query').value = '';
  $('chips').replaceChildren(...['All', ...subjectNames()].map(n => {
    const b = el('button', '', n);
    b.type = 'button';
    b.onclick = () => { subject = n; results(); };
    return b;
  }));
  fill('latest', lessons);
}

// Browser storage can be blocked, so the site also works without it
function read(key, fallback) {
  try { return JSON.parse(localStorage.getItem('shelf-' + key)) ?? fallback; } catch { return fallback; }
}
function write(key, value) {
  try { localStorage.setItem('shelf-' + key, JSON.stringify(value)); } catch {}
}
const storedSaved = read('saved', []);
let saved = new Set(Array.isArray(storedSaved) ? storedSaved : []);
const storedDone = read('done', []);
let done = new Set(Array.isArray(storedDone) ? storedDone : []);
let positions = read('positions', {});
if (!positions || typeof positions !== 'object') positions = {};
let lastByExam = read('last-by-exam', {});
if (!lastByExam || typeof lastByExam !== 'object') lastByExam = {};
let speed = [0.75, 1, 1.25, 1.5, 2].includes(read('speed', 1)) ? read('speed', 1) : 1;
let ready = false; // true once the current video can accept a position

const clock = s => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, '0')}`;
const inSubject = name => lessons.filter(v => v.subject === name).sort((a, b) => a.order - b.order);
const subjectNames = () => [...new Set([...lessons].sort((a, b) => a.order - b.order).map(v => v.subject))];
const slug = name => name.toLowerCase().replace(/[^a-z0-9]+/g, '-');

function savePosition() {
  if (!current || !ready) return;
  const video = $('video'), t = video.currentTime;
  if (t >= 1 && !video.ended) {
    positions[current.id] = t;
    lastByExam[exam.id] = current.id;
    write('last-by-exam', lastByExam);
  } else delete positions[current.id];
  write('positions', positions);
}

function doneButton() {
  const on = done.has(current.id);
  $('done').textContent = on ? 'Done ✓' : 'Mark as done';
  $('done').setAttribute('aria-pressed', on);
}

function subjectPage(name) {
  const items = inSubject(name);
  const count = items.filter(v => done.has(v.id)).length;
  $('subjectName').textContent = name;
  $('subjectCount').textContent = `${count} of ${items.length} lessons done`;
  $('subjectBar').max = items.length;
  $('subjectBar').value = count;
  const chapters = [...new Set(items.map(v => v.topic))];
  $('chapters').replaceChildren(...chapters.flatMap((topic, i) => {
    const ol = el('ol', 'lessons');
    ol.append(...items.filter(v => v.topic === topic).map(v => {
      const li = el('li'), a = el('a', done.has(v.id) ? 'finished' : ''), text = el('span');
      a.href = '#watch-' + v.id;
      const note = done.has(v.id) ? 'Done' : positions[v.id] ? 'Continue from ' + clock(positions[v.id]) : 'Not completed';
      text.append(el('strong', '', v.title), el('small', '', note));
      a.append(el('span', 'number', done.has(v.id) ? '✓' : String(items.indexOf(v) + 1)), text);
      li.append(a);
      return li;
    }));
    return [el('h2', '', `Chapter ${i + 1}: ${topic}`), ol];
  }));
}

function home() {
  const finished = lessons.filter(v => done.has(v.id)).length;
  $('homeTitle').textContent = `Your ${exam.name} study plan`;
  $('examCount').textContent = `${finished} of ${lessons.length} lessons done`;
  $('examBar').max = lessons.length;
  $('examBar').value = finished;
  $('subjects').replaceChildren(...subjectNames().map((n, i) => {
    const b = el('button', 'tone' + (i % 4), n), items = inSubject(n);
    b.type = 'button';
    b.append(el('small', '', `${items.filter(v => done.has(v.id)).length}/${items.length} done`));
    b.onclick = () => { location.hash = 'subject-' + slug(n); };
    return b;
  }));
  let v = lessons.find(o => o.id === lastByExam[exam.id]), label = 'Continue watching';
  if (v && !positions[v.id]) {
    // The last lesson is finished, so offer the next unfinished one in that subject
    const items = inSubject(v.subject);
    v = items.slice(items.indexOf(v) + 1).find(o => !done.has(o.id));
    label = 'Up next';
  }
  $('resume').hidden = !v;
  if (v) {
    const from = positions[v.id] ? ` from ${clock(positions[v.id])}` : '';
    $('resume').href = '#watch-' + v.id;
    $('resume').replaceChildren(el('small', '', label + from), el('strong', '', v.title));
  }
}

function cover(v) {
  const c = el('span', 'cover ' + v.tone);
  if (v.poster) {
    const img = el('img');
    Object.assign(img, { src: v.poster, alt: '', loading: 'lazy' });
    c.classList.add('photo');
    c.append(img);
  } else c.textContent = v.cover || v.topic;
  return c;
}

function tile(v) {
  const a = el('a', 'tile');
  a.href = '#watch-' + v.id;
  a.append(cover(v), el('strong', '', v.title), el('small', '', `${v.subject} · ${v.topic}`));
  return a;
}
const fill = (id, items) => $(id).replaceChildren(...items.map(tile));

function results() {
  const words = $('query').value.toLowerCase().split(/\s+/).filter(Boolean);
  const found = lessons.filter(v => {
    const text = [v.title, v.subject, v.topic, ...v.tags].join(' ').toLowerCase();
    return (subject === 'All' || v.subject === subject) && words.every(w => text.includes(w));
  });
  fill('results', found);
  $('none').hidden = found.length > 0;
  [...$('chips').children].forEach(b => b.setAttribute('aria-pressed', b.textContent === subject));
}

function saveButton() {
  const on = saved.has(current.id);
  $('save').textContent = on ? 'Saved ✓' : 'Save';
  $('save').setAttribute('aria-pressed', on);
}

function quiz(v) {
  $('score').textContent = '';
  const items = v.quiz || [];
  $('quizHead').hidden = $('quiz').hidden = !items.length;
  $('questions').replaceChildren(...items.map((item, i) => {
    const box = el('fieldset');
    box.append(el('legend', '', `${i + 1}. ${item.q}`), ...item.options.map((option, j) => {
      const label = el('label'), input = el('input');
      Object.assign(input, { type: 'radio', name: 'q' + i, id: `q${i}-${j}`, value: j });
      input.onchange = () => {
        $('score').textContent = '';
        box.querySelector('p')?.remove();
      };
      label.append(input, el('span', '', option));
      return label;
    }));
    return box;
  }));
}

function checkQuiz(event) {
  event.preventDefault();
  const boxes = [...$('questions').children];
  const picks = boxes.map(box => box.querySelector('input:checked'));
  if (picks.some(p => !p)) {
    $('score').textContent = 'Answer every question first.';
    return;
  }
  let right = 0;
  boxes.forEach((box, i) => {
    const item = current.quiz[i], ok = Number(picks[i].value) === item.answer;
    if (ok) right++;
    box.querySelector('p')?.remove();
    box.append(el('p', '', ok ? '✓ Correct' : '✗ Correct answer: ' + item.options[item.answer]));
  });
  $('score').textContent = `Score: ${right} out of ${boxes.length}`;
}

function themeLabel() {
  const set = document.documentElement.dataset.theme;
  const dark = set ? set === 'dark' : matchMedia('(prefers-color-scheme: dark)').matches;
  $('theme').textContent = dark ? 'Light mode' : 'Dark mode';
  return dark;
}

function watch(v) {
  ready = false;
  current = v;
  $('video').poster = v.poster || '';
  $('video').src = v.video;
  $('title').textContent = v.title;
  $('meta').textContent = `${v.subject} · ${v.topic}`;
  $('download').href = v.video;
  $('download').download = v.id + '.mp4';
  $('status').textContent = '';
  const notes = v.notes || [];
  $('notesHead').hidden = $('notes').hidden = !notes.length;
  $('notes').replaceChildren(...notes.map(n => el('li', '', n)));
  const score = o => (o.topic === v.topic ? 4 : 0) + (o.subject === v.subject ? 2 : 0)
    + o.tags.filter(t => v.tags.includes(t)).length;
  fill('related', lessons.filter(o => o !== v && score(o) > 0).sort((a, b) => score(b) - score(a)).slice(0, 3));
  const items = inSubject(v.subject), i = items.indexOf(v);
  for (const [id, other] of [['prev', items[i - 1]], ['next', items[i + 1]]]) {
    $(id).disabled = !other;
    $(id).onclick = () => { location.hash = 'watch-' + other.id; };
  }
  $('back').textContent = '← ' + v.subject + ' chapters';
  $('back').href = '#subject-' + slug(v.subject);
  quiz(v);
  saveButton();
  doneButton();
}

function route() {
  if (!all.length) return;
  savePosition();
  ready = false;
  $('video').pause();
  const hash = location.hash.slice(1);
  // A saved or shared lesson may belong to another exam, so switch to that exam
  const wanted = hash.startsWith('watch-') ? hash.slice(6) : null;
  if (wanted && !lessons.some(v => v.id === wanted)) {
    const other = exams.find(e => e.subjects.some(s => s.lessons.includes(wanted)));
    if (other) useExam(other);
  }
  const video = lessons.find(v => v.id === wanted);
  const name = subjectNames().find(n => 'subject-' + slug(n) === hash);
  let view = video ? 'watch' : name ? 'subject' : ['search', 'saved', 'exams'].includes(hash) ? hash : 'home';
  if (!exam) view = 'exams';
  for (const id of ['exams', 'home', 'subject', 'search', 'saved', 'watch']) $(id).hidden = id !== view;
  $('examSwitch').textContent = exam ? `${exam.name} · Change exam` : 'Choose exam';
  document.querySelector('nav').hidden = !exam;
  if (view === 'exams') {
    [...$('examList').children].forEach(b => b.setAttribute('aria-pressed', b.dataset.id === exam?.id));
  }
  const tab = view === 'subject' ? 'home' : view;
  document.querySelectorAll('nav a').forEach(a => {
    if (a.dataset.tab === tab) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
  });
  if (video) watch(video);
  if (view === 'home') home();
  if (view === 'subject') subjectPage(name);
  if (view === 'search') results();
  if (view === 'saved') {
    // Saved lessons from every exam
    const items = all.filter(v => saved.has(v.id)).map(v => lessons.find(o => o.id === v.id)
      || { ...v, tone: 'tone0' });
    fill('savedList', items);
    $('nosaved').hidden = items.length > 0;
  }
  window.scrollTo(0, 0);
}

$('video').addEventListener('loadedmetadata', () => {
  const video = $('video'), at = positions[current.id];
  video.defaultPlaybackRate = video.playbackRate = speed;
  if (at > 0 && at < video.duration - 1) {
    video.currentTime = at;
    $('status').textContent = 'Ready to continue from ' + clock(at) + '.';
  }
  ready = true;
});
$('video').addEventListener('timeupdate', savePosition);
$('video').addEventListener('pause', savePosition);
$('video').addEventListener('ended', () => {
  done.add(current.id);
  write('done', [...done]);
  savePosition();
  doneButton();
  $('status').textContent = 'Lesson completed.';
});
window.addEventListener('pagehide', savePosition);
$('speed').value = String(speed);
$('speed').addEventListener('change', () => {
  speed = Number($('speed').value);
  $('video').defaultPlaybackRate = $('video').playbackRate = speed;
  write('speed', speed);
});
$('restart').addEventListener('click', () => {
  $('video').currentTime = 0;
  delete positions[current.id];
  write('positions', positions);
  $('status').textContent = '';
});
$('done').addEventListener('click', () => {
  if (done.has(current.id)) done.delete(current.id); else done.add(current.id);
  write('done', [...done]);
  doneButton();
});
$('query').addEventListener('input', results);
$('save').addEventListener('click', () => {
  if (saved.has(current.id)) saved.delete(current.id); else saved.add(current.id);
  write('saved', [...saved]);
  saveButton();
});
window.addEventListener('hashchange', route);

$('quiz').addEventListener('submit', checkQuiz);

const storedTheme = read('theme', null);
if (storedTheme === 'dark' || storedTheme === 'light') document.documentElement.dataset.theme = storedTheme;
themeLabel();
$('theme').addEventListener('click', () => {
  const next = themeLabel() ? 'light' : 'dark';
  document.documentElement.dataset.theme = next;
  write('theme', next);
  themeLabel();
});

const load = file => fetch(file).then(r => { if (!r.ok) throw new Error(r.status); return r.json(); });
Promise.all([load('videos.json'), load('courses.json')])
  .then(([videos, courses]) => {
    all = videos;
    exams = courses;
    if (!exams.length) {
      document.querySelector('nav').hidden = true;
      document.querySelector('.bar').hidden = true;
      $('error').hidden = false;
      $('error').textContent = 'No lessons yet. Please check again later.';
      return;
    }
    $('examList').replaceChildren(...exams.map((e, i) => {
      const b = el('button', 'tone' + (i % 4));
      b.type = 'button';
      b.dataset.id = e.id;
      b.append(el('strong', '', e.name), el('small', '', e.about));
      b.onclick = () => {
        savePosition();
        useExam(e);
        if (location.hash === '#home') route(); else location.hash = 'home';
      };
      return b;
    }));
    const chosen = exams.find(e => e.id === read('exam', null)) || (exams.length === 1 ? exams[0] : null);
    if (chosen) useExam(chosen);
    route();
  })
  .catch(() => {
    $('error').hidden = false;
    $('error').textContent = 'Lessons could not load. Refresh the page. If you opened the file directly, run it through a web server.';
  });
