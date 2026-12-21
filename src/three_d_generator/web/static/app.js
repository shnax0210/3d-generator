const POLL_MS = 1500;
const MODELS_REDO_WARNING = 'Redo of step "models" submits a new paid Tripo job (about 45 credits per part). Continue?';

const $ = (selector) => document.querySelector(selector);

let meta;
let job;
let selected = decodeURIComponent(location.hash.slice(1)) || null;
let product = null;
let summary = '';
let reloadTime = Date.now();
let viewerToken = 0;

function h(tag, props = {}, ...children) {
    const el = Object.assign(document.createElement(tag), props);
    el.append(...children.flat(Infinity).filter((child) => child != null && child !== false));
    return el;
}

function showError(error) {
    console.error(error);
    $('#error').textContent = error?.message ?? String(error);
    $('#error').hidden = false;
}

function formatDetail(detail) {
    if (Array.isArray(detail)) {
        return detail.map((item) => (typeof item === 'string' ? item : `${(item.loc ?? []).join('.')}: ${item.msg}`)).join('\n');
    }
    return typeof detail === 'object' ? JSON.stringify(detail) : String(detail);
}

async function api(path, { method = 'GET', json, file } = {}) {
    const headers = {};
    if (json !== undefined) headers['Content-Type'] = 'application/json';
    if (file) headers['Content-Type'] = file.type || 'application/octet-stream';
    const response = await fetch(path, { method, headers, body: json !== undefined ? JSON.stringify(json) : file });
    const text = await response.text();
    const data = response.headers.get('content-type')?.includes('json') && text ? JSON.parse(text) : text;
    if (response.ok) return data;
    const detail = formatDetail(data?.detail ?? data);
    throw Object.assign(new Error(`${method} ${path} failed with ${response.status}:\n${detail}`), { status: response.status, detail });
}

const productPath = () => `/api/products/${encodeURIComponent(selected)}`;
const fileUrl = (path) => `/files/${selected}/${path}?t=${reloadTime}`;
const partFileUrl = (part, file) => fileUrl(`parts/${part.id}/${file}`);

function setJob(next) {
    job = next;
    renderJob();
}

function renderJob() {
    const parts = [job.product ?? '-', job.state];
    if (job.step) parts.push(`step: ${job.step}`);
    if (job.review) parts.push(`review: ${job.review}`);
    if (job.error) parts.push(`error: ${job.error}`);
    $('#status').textContent = parts.join(' | ');
    $('#status').dataset.state = job.state;

    const log = (job.log ?? []).join('\n');
    if ($('#log').textContent !== log) {
        $('#log').textContent = log;
        $('#log').scrollTop = $('#log').scrollHeight;
    }

    const running = job.state === 'running';
    document.querySelectorAll('.mut').forEach((el) => (el.disabled = running));
    $('#continue').disabled = job.state !== 'waiting';
    $('#stop').disabled = !['running', 'waiting'].includes(job.state);
}

async function pollJob() {
    const previous = job;
    setJob(await api('/api/job'));
    if (previous.state !== job.state || previous.step !== job.step) await loadProduct();
}

async function pollLoop() {
    try {
        await pollJob();
    } finally {
        setTimeout(pollLoop, POLL_MS);
    }
}

async function loadProducts() {
    const names = await api('/api/products');
    $('#products').replaceChildren(...names.map((name) => h('li', {
        textContent: name,
        className: name === selected ? 'selected' : '',
        onclick: () => selectProduct(name),
    })));
}

async function selectProduct(name) {
    selected = name;
    location.hash = name;
    await Promise.all([loadProducts(), loadProduct()]);
}

async function loadProduct() {
    if (!selected) return;
    const data = await api(productPath());
    product = data.product;
    summary = data.summary;
    reloadTime = Date.now();
    renderProduct();
}

function renderProduct() {
    $('#product-name').textContent = `- ${product.name}`;
    renderScene();
    $('#parts').replaceChildren(...product.parts.map(renderPart));
    renderPackage();
    renderJob();
}

function renderScene() {
    const boxes = product.parts.filter((part) => part.bbox).map((part) => {
        const [x0, y0, x1, y1] = part.bbox;
        return h('div', {
            className: 'box',
            title: part.name,
            style: `left:${x0 * 100}%;top:${y0 * 100}%;width:${(x1 - x0) * 100}%;height:${(y1 - y0) * 100}%`,
        }, h('span', { textContent: part.id }));
    });
    $('#scene').replaceChildren(h('img', { src: fileUrl(product.scene), alt: 'scene' }), ...boxes);
}

function thumbnail(url, title) {
    return h('a', { href: url, target: '_blank' }, h('img', { src: url, title, loading: 'lazy' }));
}

function textEditor(value, multiline = false) {
    const el = h(multiline ? 'textarea' : 'input', { value: value ?? '' });
    return { el, read: () => el.value };
}

function numberEditor(value, step = 'any') {
    const el = h('input', { type: 'number', step, value: value ?? '' });
    return { el, read: () => (el.value === '' ? null : Number(el.value)) };
}

function selectEditor(options, value) {
    const el = h('select', {}, options.map((option) => h('option', { value: option, textContent: option })));
    el.value = value ?? '';
    return { el, read: () => el.value };
}

function bboxEditor(bbox) {
    const inputs = [0, 1, 2, 3].map((i) => numberEditor(bbox?.[i], '0.001'));
    return { el: h('span', { className: 'bbox' }, inputs.map((input) => input.el)), read: () => inputs.map((input) => input.read()) };
}

function colorEditor(value) {
    const editor = selectEditor(Object.keys(meta.palette), value);
    const swatch = h('span', { className: 'swatch' });
    const paint = () => (swatch.style.background = meta.palette[editor.el.value] ?? 'transparent');
    editor.el.addEventListener('change', paint);
    paint();
    return { el: h('span', {}, editor.el, swatch), read: editor.read };
}

function partInfo(part) {
    const lines = [];
    if (part.check) {
        const { passed, failures = [], minWallP5Mm, overhangPct } = part.check;
        lines.push(`Check: ${passed ? 'passed' : `FAILED: ${failures.join('; ')}`}. Min wall p5: ${minWallP5Mm} mm, overhang: ${overhangPct} %`);
    }
    if (part.review) lines.push(`Review: ${part.review.verdict}. ${part.review.notes ?? ''}`);
    if (part.rejectReason) lines.push(`Reject reason: ${part.rejectReason}`);
    return lines.map((line) => h('p', { className: 'info', textContent: line }));
}

function renderPart(part) {
    const partPath = `${productPath()}/parts/${encodeURIComponent(part.id)}`;
    const message = h('span', { className: 'msg' });

    const editors = {
        status: selectEditor(meta.statuses, part.status),
        name: textEditor(part.name),
        description: textEditor(part.description, true),
        count: numberEditor(part.count, '1'),
        bbox: bboxEditor(part.bbox),
        targetSizeMm: numberEditor(part.targetSizeMm),
        color: colorEditor(part.color),
    };
    const initial = Object.fromEntries(Object.entries(editors).map(([key, editor]) => [key, JSON.stringify(editor.read())]));

    async function save() {
        const changes = Object.fromEntries(Object.entries(editors)
            .map(([key, editor]) => [key, editor.read()])
            .filter(([key, value]) => JSON.stringify(value) !== initial[key]));
        if (!Object.keys(changes).length) {
            message.textContent = 'No changes';
            return;
        }
        try {
            await api(partPath, { method: 'PATCH', json: changes });
        } catch (error) {
            if (error.status !== 422) throw error;
            message.textContent = error.detail;
            return;
        }
        await loadProduct();
    }

    async function uploadReference(event) {
        await api(`${partPath}/reference`, { method: 'PUT', file: event.target.files[0] });
        await loadProduct();
    }

    const redoStep = selectEditor(meta.redoSteps, meta.redoSteps[0]);
    async function redo() {
        const step = redoStep.read();
        if (step === 'models' && !confirm(MODELS_REDO_WARNING)) return;
        setJob(await api(`${partPath}/redo?step=${encodeURIComponent(step)}`, { method: 'POST' }));
    }

    const images = [
        part.crop && ['crop', part.crop],
        part.reference?.file && ['reference', part.reference.file],
        ...(part.renders ?? []).map((file) => [file, file]),
    ].filter(Boolean);

    return h('article', { className: 'card', id: `part-${part.id}` },
        h('header', {}, h('b', { textContent: part.id }), h('span', { textContent: `${part.kind} x${part.count}` })),
        h('div', { className: 'thumbs' }, images.map(([title, file]) => thumbnail(partFileUrl(part, file), title))),
        partInfo(part),
        h('div', { className: 'fields' }, Object.entries(editors).map(([key, editor]) => [h('label', { textContent: key }), editor.el])),
        h('div', { className: 'actions' }, h('button', { className: 'mut', textContent: 'Save', onclick: save }), message),
        h('div', { className: 'actions' },
            h('label', { textContent: 'Reference ' }, h('input', { type: 'file', accept: 'image/*', className: 'mut', onchange: uploadReference })),
        ),
        h('div', { className: 'actions' },
            redoStep.el,
            h('button', { className: 'mut', textContent: 'Redo', onclick: redo }),
            part.model?.stl && h('button', { textContent: 'View 3D', onclick: () => openViewer(part) }),
        ),
    );
}

function renderPackage() {
    const files = [...(product.package?.files ?? []), product.project3mf?.file].filter(Boolean);
    $('#package').replaceChildren(
        product.overview ? thumbnail(fileUrl(product.overview), 'overview') : '',
        h('ul', {}, files.map((file) => h('li', {}, h('a', { href: fileUrl(file), download: '', textContent: file })))),
        h('pre', { id: 'summary', textContent: summary }),
    );
}

async function openViewer(part) {
    const token = ++viewerToken;
    const container = $('#viewer-canvas');
    $('#viewer-title').textContent = `${part.id} (loading...)`;
    $('#viewer').showModal();

    const [THREE, { STLLoader }, { OrbitControls }] = await Promise.all([
        import('three'),
        import('three/addons/loaders/STLLoader.js'),
        import('three/addons/controls/OrbitControls.js'),
    ]);
    const geometry = await new STLLoader().loadAsync(partFileUrl(part, part.model.stl));
    if (token !== viewerToken || !$('#viewer').open) {
        geometry.dispose();
        return;
    }
    geometry.center();
    geometry.computeBoundingSphere();
    const radius = geometry.boundingSphere.radius;
    const size = geometry.boundingBox.getSize(new THREE.Vector3());
    $('#viewer-title').textContent = `${part.id} (${size.toArray().map((v) => v.toFixed(1)).join(' x ')} mm)`;

    const material = new THREE.MeshStandardMaterial({ color: meta.palette[part.color] ?? '#cccccc' });
    const scene = new THREE.Scene();
    scene.background = new THREE.Color('#dde3ea');
    scene.add(new THREE.Mesh(geometry, material));
    const hemisphere = new THREE.HemisphereLight('#ffffff', '#555555', 2);
    hemisphere.position.set(0, 0, 1);
    scene.add(hemisphere);

    const camera = new THREE.PerspectiveCamera(45, container.clientWidth / container.clientHeight, radius / 100, radius * 100);
    camera.up.set(0, 0, 1);
    camera.position.set(1, -1.6, 1).normalize().multiplyScalar(radius * 2.8);
    const headlight = new THREE.DirectionalLight('#ffffff', 1.5);
    camera.add(headlight);
    scene.add(camera);

    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(devicePixelRatio);
    renderer.setSize(container.clientWidth, container.clientHeight);
    container.replaceChildren(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    const render = () => renderer.render(scene, camera);
    controls.addEventListener('change', render);
    render();

    $('#viewer').addEventListener('close', () => {
        controls.dispose();
        geometry.dispose();
        material.dispose();
        renderer.dispose();
        renderer.domElement.remove();
    }, { once: true });
}

async function startJob() {
    if (!selected) throw new Error('Select a product first');
    const reviews = [...document.querySelectorAll('#reviews input:checked')].map((input) => input.value);
    setJob(await api('/api/job', { method: 'POST', json: { name: selected, start: $('#from').value, end: $('#to').value, reviews } }));
}

async function createProduct(event) {
    event.preventDefault();
    const form = event.target;
    const file = form.elements.scene.files[0];
    const name = form.elements.name.value;
    const ext = `.${file.name.split('.').pop().toLowerCase()}`;
    await api(`/api/products?name=${encodeURIComponent(name)}&ext=${encodeURIComponent(ext)}`, { method: 'POST', file });
    form.reset();
    await selectProduct(name);
}

function renderRunControls() {
    const options = () => meta.steps.map((step) => h('option', { value: step, textContent: step }));
    $('#from').replaceChildren(...options());
    $('#to').replaceChildren(...options());
    $('#to').value = meta.steps.at(-1);
    $('#reviews').replaceChildren(...meta.reviews.map((review) => h('label', {}, h('input', { type: 'checkbox', value: review }), ` ${review}`)));
}

async function init() {
    window.addEventListener('unhandledrejection', (event) => showError(event.reason));
    window.addEventListener('error', (event) => showError(event.error ?? event.message));
    $('#error').onclick = () => ($('#error').hidden = true);
    $('#viewer-close').onclick = () => $('#viewer').close();
    $('#new-product').onsubmit = createProduct;
    $('#start').onclick = startJob;
    $('#continue').onclick = async () => setJob(await api('/api/job/continue', { method: 'POST' }));
    $('#stop').onclick = async () => setJob(await api('/api/job/stop', { method: 'POST' }));

    [meta, job] = await Promise.all([api('/api/meta'), api('/api/job')]);
    renderRunControls();
    renderJob();
    await Promise.all([loadProducts(), loadProduct()]);
    setTimeout(pollLoop, POLL_MS);
}

init();
