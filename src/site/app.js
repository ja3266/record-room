'use strict'

const $ = selector => document.querySelector(selector)
const q = $('#q'), genre = $('#genre'), sort = $('#sort'), pick = $('#pick')
const dialog = $('dialog'), main = $('main')
const clean = s => s.toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g,'')
let records = [], shown = [], demo = false
const trail = []

function add(parent, tag, text = '', name = '') {
  const el = document.createElement(tag)
  el.textContent = text
  if (name) el.className = name
  parent.append(el)
  return el
}

// Original graphic sleeves stand in for missing covers. Keep catalog text out of SVG markup.
const palettes = [
  ['#102352','#5380ff','#d1e1fa'], ['#e69090','#8b1648','#ffcda1'],
  ['#ee6326','#551a39','#ffce63'], ['#231737','#e65873','#7796f9'],
  ['#112d27','#ed5738','#a9dc57'], ['#dad8c8','#333c49','#faf8ed'],
  ['#f2d095','#9e3329','#201c29'], ['#101627','#7ca9e6','#d3e693'],
  ['#3a173b','#ff9b38','#f55245'], ['#a3cce2','#203254','#e4eced']
]
function sleeve(art, r) {
  const n = r.index % palettes.length
  const [paper, ink, light] = palettes[n]
  const repeat = (count, draw) => Array.from({length:count}, (_, i) => draw(i)).join('')
  const designs = [
    () => repeat(13,i => `<rect x="${i*20-45}" y="${88+i*5}" width="13" height="224" transform="translate(80 -22) skewX(-20)" fill="${i%4 ? ink : light}"/>`),
    () => repeat(11,i => `<ellipse cx="121" cy="${136+6*i}" rx="${113-i*8}" ry="${74-i*5}" fill="${i%2 ? light : ink}"/>`),
    () => `<circle cx="120" cy="138" r="84" fill="${light}"/>`+ repeat(14,i => `<path d="M0 ${170+i*6} Q60 ${90+i*3} 130 ${171+i*6} T260 ${131+i*9} V250H0Z" fill="${i%2 ? paper : ink}"/>`),
    () => repeat(27,i => `<circle cx="175" cy="200" r="${8+i*6.1}" stroke="${i%2 ? light : ink}" fill="none" stroke-width="3"/>`),
    () => repeat(16,i => `<ellipse cx="120" cy="152" rx="36" ry="98" fill="none" stroke="${i%2 ? ink : light}" stroke-width="5" transform="rotate(${i*11.25} 120 152)"/>`),
    () => repeat(60,i => `<path d="M-10 ${88+i*3} C100 ${173+i*2} 121 ${-60+i*5} 250 ${124+i*2}" fill="none" stroke="${i%4 ? ink : light}" stroke-width="1.1"/>`),
    () => `<circle cx="118" cy="148" r="87" fill="${ink}"/><circle cx="170" cy="178" r="87" fill="${light}"/><circle cx="168" cy="122" r="28" fill="${paper}"/>`,
    () => repeat(8,i => `<path d="M-10 ${224-i*18}L${110+i*18} ${48+i*3}l60 67-75 145Z" fill="${i%2 ? ink : light}" opacity=".62"/>`),
    () => repeat(24,i => `<ellipse cx="${40+i*7}" cy="150" rx="${22+9*Math.sin(i*.4)}" ry="${60+30*Math.sin(i*.35)}" stroke="${i<12 ? ink : light}" stroke-width="3" fill="none"/>`),
    () => repeat(13,i => `<path d="M${i*20} 245V${60+(i*37)%80}l17 -6V245Z" fill="${i%3 ? ink : light}"/>`)
  ]
  art.style.background = paper
  art.innerHTML = `<svg aria-hidden="true" viewBox="0 0 240 240">${designs[n]()}
    <g fill="${[1,2,5,6,9].includes(n) ? '#201823' : '#fbf4e7'}" font-family="Helvetica Neue,Arial,sans-serif">
      <text x="13" y="26" font-size="17" font-weight="800" letter-spacing="-.6"/>
      <text x="14" y="43" font-size="9" font-weight="600" letter-spacing="1.2"/>
    </g></svg>`
  const labels = art.querySelectorAll('text')
  labels[0].textContent = r.title.length > 24 ? r.title.slice(0,23)+'…' : r.title
  labels[1].textContent = r.artist.toUpperCase().slice(0,26)
  for (const label of labels) {
    if (label.textContent.length > (label === labels[0] ? 21 : 24)) {
      label.setAttribute('textLength','210')
      label.setAttribute('lengthAdjust','spacingAndGlyphs')
    }
  }
}

function showCover(art, id) {
  const img = add(art,'img')
  img.alt = ''
  img.loading = art.closest('dialog') ? 'eager' : 'lazy'
  img.onerror = () => {
    img.remove()
    if (!art.firstElementChild) sleeve(art, records[Number(art.dataset.index)])
  }
  img.src = '/covers/'+id+'.jpg'
}

function artwork(parent, r) {
  const art = add(parent,'span','','art')
  art.dataset.index = r.index
  if (!r.cover || !r.id || parent.id === 'label') sleeve(art,r)
  if (r.cover && r.id) showCover(art,r.id)
}

function card(parent, r, reason) {
  const btn = add(parent,'button','','record')
  btn.setAttribute('aria-haspopup','dialog')
  artwork(btn,r)
  const caption = add(btn,'span','','caption')
  add(caption,'b',r.title)
  const line = add(caption,'small')
  add(line,'span',r.artist)
  if (r.year) {
    add(line,'em','·')
    add(line,'span',r.year)
  }
  if (reason) add(caption,'span',reason,'reason')
  if (parent === main) add(btn,'span',r.genres.slice(0,2).join(' / '),'meta')
  btn.onclick = () => detail(r)
}

// Rank the full shelf, even during a search. Year only breaks ties between musical matches.
function similar(current) {
  const shared = (a,b) => a.filter(value => b.includes(value))
  const ranked = []
  const seen = new Set([current.key])
  for (const item of records) {
    if (item.key === current.key) continue
    const artist = item.artist === current.artist && !['Various','Unknown Artist',''].includes(item.artist)
    const styles = shared(item.styles,current.styles)
    const genres = shared(item.genres,current.genres)
    const score = (artist ? 10 : 0) + 4*styles.length + genres.length
    const reason = artist ? 'Same artist' : styles[0] || genres[0]
    if (!score) continue
    const distance = item.year && current.year ? Math.abs(item.year-current.year) : Infinity
    ranked.push({item,score,distance,reason})
  }
  ranked.sort((a,b) => b.score-a.score || a.distance-b.distance)
  const result = []
  for (const {item,reason} of ranked) {
    if (seen.has(item.key)) continue
    result.push({item,reason})
    seen.add(item.key)
    if (result.length === 4) break
  }
  return result
}

function detail(r, picked = false) {
  dialog.setAttribute('aria-labelledby','album')
  again.hidden = !picked || shown.length < 2
  const article = $('article')
  dialog.style.setProperty('--peak', (20+(r.index*37)%65)+'%')
  article.hidden = false
  article.classList.toggle('reveal',picked)
  article.replaceChildren()
  artwork(article,r)
  const info = add(article,'div','','info')
  add(info,'h2',r.title).id = 'album'
  add(info,'p',r.artist)
  const dl = add(info,'dl')
  for (const [name,value] of [
    ['Year',r.year],['Genre',r.genres.join(', ')],['Style',r.styles.join(', ')],
    ['Format',r.format],['Label',r.label],['Catalog no.',r.catno]
  ]) {
    if (!value) continue
    add(dl,'dt',name)
    add(dl,'dd',value)
  }
  if (r.id) {
    const a = add(info,'a','View pressing on Discogs ↗')
    a.href = 'https://www.discogs.com/release/'+r.id
    a.target = '_blank'
    a.rel = 'noopener'
  }
  const matches = similar(r)
  $('#related').hidden = !matches.length
  const row = $('#related > div')
  row.replaceChildren()
  for (const {item,reason} of matches) card(row,item,reason)
  trail.push({record:r,picked})
  $('#back').hidden = trail.length < 2
  if (!dialog.open) dialog.showModal()
  else {
    const focus = picked ? $('#album') : $('#back').hidden ? $('#closeBtn') : $('#back')
    if (picked) focus.tabIndex = -1
    focus.focus({preventScroll:true})
  }
  dialog.scrollTop = 0
}
$('#back').onclick = () => {
  trail.pop()
  const {record,picked} = trail.pop()
  detail(record,picked)
}
$('#closeBtn').onclick = () => dialog.close()
dialog.onclose = () => {
  if (dialog.open) return
  stopSpin()
  trail.length = 0
}
dialog.onclick = e => {
  if (e.target !== dialog) return
  const box = dialog.getBoundingClientRect()
  if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) dialog.close()
}
// Draw once, then slow the label changes down to land on that record.
const turntable = $('#turntable'), again = $('#again')
let lastPick, spinTimer

function stopSpin() {
  clearTimeout(spinTimer)
  turntable.hidden = true
  $('#label').replaceChildren()
}

function spin() {
  if (!shown.length || !turntable.hidden) return
  const pool = shown.length > 1 ? shown.filter(r => r !== lastPick) : shown
  const winner = pool[Math.floor(Math.random()*pool.length)]
  function reveal() {
    if (!turntable.hidden && !dialog.open) return
    stopSpin()
    lastPick = winner
    trail.length = 0
    detail(winner, true)
  }
  if (reduced.matches) return reveal()

  $('article').hidden = $('#related').hidden = again.hidden = $('#back').hidden = true
  dialog.style.setProperty('--peak','50%')
  dialog.setAttribute('aria-labelledby','spinning')
  $('#spinning').textContent = shown.length === 1 ? 'One matching record' : 'Picking from '+shown.length+' records'
  turntable.hidden = false
  if (!dialog.open) dialog.showModal()
  else $('#closeBtn').focus()
  dialog.scrollTop = 0

  const others = shown.filter(r => r !== winner)
  const start = Math.floor(Math.random()*others.length)
  const intervals = others.length ? [115,135,170,230,320,600] : [1570]
  function changeLabel(i) {
    if (!dialog.open) return
    const final = i === intervals.length-1
    const label = $('#label')
    label.replaceChildren()
    artwork(label, final ? winner : others[(start+i)%others.length])
    spinTimer = setTimeout(final ? reveal : () => changeLabel(i+1), intervals[i])
  }
  changeLabel(0)
}
pick.onclick = again.onclick = spin

// Require two quick reversals on one axis. A single bump or tilt isn't a shake.
const shake = $('#shake'), motionStatus = $('#motionStatus')
$('.motion').hidden = !navigator.maxTouchPoints
let sensorTimer, peak, reversals = 0, cooldown = 0

const readable = a => a && [a.x,a.y,a.z].every(Number.isFinite)
function motion(event) {
  const linear = readable(event.acceleration)
  const a = linear ? event.acceleration : event.accelerationIncludingGravity
  if (!readable(a)) return
  clearTimeout(sensorTimer)
  const now = performance.now()
  if (document.hidden || now < cooldown || !shown.length || (dialog.open && again.hidden) ||
      document.activeElement === q) {
    peak = null
    return
  }
  const axes = [a.x,a.y,a.z]
  const axis = axes.reduce((best,v,i) => Math.abs(v) > Math.abs(axes[best]) ? i : best, 0)
  const value = axes[axis]
  if (Math.abs(value) < (linear ? 12 : 15)) return
  if (!peak || now - peak.time > 380) reversals = 0
  else if (now - peak.time < 55 || axis !== peak.axis || value*peak.value >= 0) return
  else reversals++
  peak = {time:now,axis,value}
  if (reversals < 2) return
  peak = null
  cooldown = now + 2400
  spin()
}

function disableShake(message = '') {
  window.removeEventListener('devicemotion',motion)
  clearTimeout(sensorTimer)
  peak = null
  shake.setAttribute('aria-pressed','false')
  motionStatus.textContent = message
}

shake.onclick = async () => {
  if (shake.getAttribute('aria-pressed') === 'true') return disableShake()
  if (!window.isSecureContext) return disableShake('Shake needs HTTPS. Tap the record icon to pick instead.')
  if (!window.DeviceMotionEvent) return disableShake('Motion unavailable. Tap the record icon to pick instead.')
  shake.disabled = true
  try {
    if (DeviceMotionEvent.requestPermission && await DeviceMotionEvent.requestPermission() !== 'granted') {
      return disableShake('Motion access denied. You can still tap the record icon.')
    }
    shake.setAttribute('aria-pressed','true')
    motionStatus.textContent = ''
    window.addEventListener('devicemotion',motion)
    sensorTimer = setTimeout(() => disableShake('No motion data. Try tapping the record icon.'), 5000)
  } catch {
    disableShake('Motion unavailable. Tap the record icon to pick instead.')
  } finally {
    shake.disabled = false
  }
}

const styleFilter = $('#style'), year = $('#year')
const decade = y => (y - y%10)+'s'
function addYears() {
  const years = [...new Set(records.map(r => Number(r.year)).filter(y => y > 0))].sort((a,b) => b-a)
  $('#years').hidden = !years.length
  if (!years.length) return
  const decades = add(year,'optgroup')
  decades.label = 'Decades'
  for (const d of new Set(years.map(decade))) add(decades,'option',d)
  const exact = add(year,'optgroup')
  exact.label = 'Release years'
  for (const y of years) add(exact,'option',y)
}

// Each menu offers the choices that still work with the other filters.
function filterRecords() {
  const words = clean(q.value.trim()).split(/\s+/)
  const genres = new Set(), styles = new Set(), years = new Set()
  const matches = []
  for (const r of records) {
    if (!words.every(w => r.search.includes(w))) continue
    const genreOK = !genre.value || r.genres.includes(genre.value)
    const styleOK = !styleFilter.value || r.styles.includes(styleFilter.value)
    const yearOK = !year.value || year.value === String(r.year) || year.value === decade(r.year)
    if (styleOK && yearOK) for (const g of r.genres) genres.add(g)
    if (genreOK && yearOK) for (const s of r.styles) styles.add(s)
    if (genreOK && styleOK && r.year) {
      years.add(String(r.year))
      years.add(decade(r.year))
    }
    if (genreOK && styleOK && yearOK) matches.push(r)
  }
  for (const [menu,available] of [[genre,genres],[styleFilter,styles],[year,years]]) {
    for (const option of menu.options) {
      option.disabled = !!option.value && !option.selected && !available.has(option.value)
    }
  }
  return matches
}

function render() {
  const key = sort.value
  shown = filterRecords()
  shown.sort((a,b) => {
    if (key === 'year') return b.year-a.year
    if (key === 'added') return (b.added || '').localeCompare(a.added || '')
    return a[key].localeCompare(b[key])
  })
  pick.disabled = !shown.length
  $('#reset').hidden = !genre.value && !styleFilter.value && !year.value && !q.value
  $('#count').textContent = shown.length ? (demo ? 'Sample collection' : 'Collection') : 'No matches'
  if (shown.length) add($('#count'),'span',shown.length+(shown.length === 1 ? ' record' : ' records'))
  main.replaceChildren()
  for (const item of shown) card(main,item)
}
$('#reset').onclick = () => { q.value = genre.value = styleFilter.value = year.value = ''; render(); q.focus() }
q.oninput = genre.onchange = styleFilter.onchange = year.onchange = sort.onchange = render
for (const view of ['list','grid']) {
  $('#'+view).onclick = () => {
    main.classList.toggle('list',view === 'list')
    for (const button of document.querySelectorAll('.views button')) button.setAttribute('aria-pressed',button.id === view)
  }
}

async function loadCatalog() {
  const response = await fetch('/collection.json')
  if (!response.ok) throw new Error('Catalog unavailable')
  return response.json()
}
async function refreshCovers() {
  try {
    const data = await loadCatalog()
    const available = new Set(data.records.filter(r => r.cover).map(r => r.id))
    for (const r of records) if (available.has(r.id)) r.cover = true
    for (const art of document.querySelectorAll('.art')) {
      const r = records[Number(art.dataset.index)]
      if (r.cover && !art.querySelector('img')) showCover(art,r.id)
    }
    if (data.pending) setTimeout(refreshCovers,12000)
  } catch { /* Keep the current list visible if the connection drops. */ }
}
loadCatalog().then(data => {
  demo = data.demo
  records = data.records
  records.forEach((r,index) => {
    r.index = index
    r.styles ||= []
    r.genres ||= []
    r.key = clean(r.artist+'\n'+r.title)
    r.search = clean([r.artist,r.title,r.year,...r.genres,...r.styles,r.label,r.catno].join(' '))
  })
  for (const g of [...new Set(records.flatMap(r => r.genres))].sort()) add(genre,'option',g)
  $('#genres').hidden = genre.options.length === 1
  for (const style of [...new Set(records.flatMap(r => r.styles))].sort()) add(styleFilter,'option',style)
  $('#styles').hidden = styleFilter.options.length === 1
  addYears()
  render()
  if (data.pending) setTimeout(refreshCovers,12000)
}).catch(() => { $('#count').textContent = 'Collection unavailable. Refresh in a minute.' })

// A folded sheet of dots, painted at most 24 times per second and only while visible.
const wave = $('#wave'), context = wave.getContext('2d')
const reduced = matchMedia('(prefers-reduced-motion: reduce)')
let phase = 0, last = 0, frame = 0, visible = true
function draw() {
  const width = wave.clientWidth, height = wave.clientHeight
  context.clearRect(0,0,width,height)
  context.fillStyle = '#c0fa65'
  const step = width < 700 ? 5 : 6
  for (let x = 0; x <= width; x += step) {
    const u = x/width
    const angle = u*11 + phase
    const glow = width < 650 ? .1 + .7*Math.exp(-Math.pow((u-.83)/.18,2))
                             : .1 + .9*Math.exp(-Math.pow((u-.68)/.26,2))
    for (let j = 0; j < 29; j++) {
      const v = j/28
      const y = height*(.39 + .21*Math.sin(angle + 2.7*v) + .36*(v-.5) + .09*Math.sin(16*u - phase + v*2))
      context.globalAlpha = glow * (.12+.66*Math.pow(1-v,1.7))
      context.beginPath()
      context.arc(x,y,1.25-.56*v,0,Math.PI*2)
      context.fill()
    }
  }
}
function tick(now) {
  if (now-last >= 1000/24) {
    phase += Math.min(80,now-last)*.00032
    last = now
    draw()
  }
  frame = requestAnimationFrame(tick)
}
function updateWave() {
  cancelAnimationFrame(frame)
  if (!visible || document.hidden || dialog.open) return
  const scale = Math.min(devicePixelRatio,2)
  wave.width = wave.clientWidth*scale
  wave.height = wave.clientHeight*scale
  context.setTransform(scale,0,0,scale,0,0)
  draw()
  if (!reduced.matches) frame = requestAnimationFrame(tick)
}
new IntersectionObserver(([entry]) => { visible = entry.isIntersecting; updateWave() }).observe(wave)
new ResizeObserver(updateWave).observe(wave)
new MutationObserver(updateWave).observe(dialog,{attributes:true,attributeFilter:['open']})
document.addEventListener('visibilitychange',updateWave)
reduced.addEventListener('change',updateWave)

const matrix = $('.matrix')
function point(x,y) {
  if (reduced.matches) return
  matrix.style.setProperty('--x',x+'px')
  matrix.style.setProperty('--y',y+'px')
}
main.addEventListener('pointermove',e => point(e.clientX,e.clientY))
main.addEventListener('pointerleave',() => point(-500,-500))
main.addEventListener('focusin',e => {
  const rect = e.target.getBoundingClientRect()
  point(rect.left+rect.width/2,rect.top+rect.height/2)
})
main.addEventListener('focusout',() => point(-500,-500))
