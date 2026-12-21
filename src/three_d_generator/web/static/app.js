const POLL_MS = 1500;
const MODELS_REDO_WARNING = 'This includes one paid Tripo job. The credits charged can vary with your settings. Continue?';

const $ = (selector) => document.querySelector(selector);

let meta;
let job;
let selected;
let product = null;
let summary = '';
let reloadTime = Date.now();
let viewerToken = 0;
const drafts = new Map();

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
const partPathFor = (part) => `${productPath()}/parts/${encodeURIComponent(part.id)}`;
const isRemoved = (part) => part.status === 'DECLINED';

function partGroups() {
    return { parts: product.parts.filter((part) => !isRemoved(part)), removed: product.parts.filter(isRemoved) };
}
const fileUrl = (path) => `/files/${selected}/${path}?t=${reloadTime}`;
const partFileUrl = (part, file) => fileUrl(`parts/${part.id}/${file}`);

function setJob(next) {
    job = next;
    renderJob();
}

function renderJob() {
    const parts = job.product ? [job.product] : [];
    if (job.step) parts.push(`step: ${job.step}`);
    if (job.review) parts.push(`review: ${job.review}`);
    if (job.error) parts.push(`error: ${job.error}`);
    $('#details').textContent = parts.join(' · ');
    if ($('#status').textContent !== job.state) $('#status').textContent = job.state;
    $('#status').dataset.state = job.state;

    const log = (job.log ?? []).join('\n');
    if ($('#log').textContent !== log) {
        $('#log').textContent = log;
        $('#log').scrollTop = $('#log').scrollHeight;
    }

    const running = job.state === 'running';
    if (running) $('#selection').close();
    document.querySelectorAll('.mut').forEach((el) => (el.disabled = running));
    const waiting = job.state === 'waiting';
    $('#start').disabled = !product || running || waiting;
    document.querySelectorAll('.redo:not(.blocked)').forEach((button) => {
        button.disabled = running || (waiting && selected !== job.product) || !!button.closest('.dirty');
    });
    $('#continue').disabled = !waiting;
    $('#stop').disabled = !running && !waiting;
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
    $('#products').replaceChildren(...names.map((name) => h('li', {}, h('a', {
        textContent: name,
        href: '#' + encodeURIComponent(name),
    }))));
    await selectProduct();
}

async function selectProduct() {
    const links = [...document.querySelectorAll('#products a')];
    const name = decodeURIComponent(location.hash.slice(1)) || links[0]?.textContent;
    if (!name) return;
    $('#selection').close();
    drafts.clear();
    $('#parts').replaceChildren();
    $('#removed-parts').replaceChildren();
    $('#removed').open = false;
    selected = name;
    product = null;
    $('#workspace').hidden = true;
    $('#product-name').textContent = name;
    for (const link of links) link.ariaCurrent = link.textContent === name ? 'page' : null;
    await loadProduct();
}

async function loadProduct() {
    if (!selected) return;
    const name = selected;
    const data = await api(productPath());
    if (selected !== name) return;
    product = data.product;
    summary = data.summary;
    reloadTime = Date.now();
    renderProduct();
}

function renderProduct() {
    $('#workspace').hidden = false;
    const { parts, removed } = partGroups();
    $('#count').textContent = parts.length;
    $('#boxes').disabled = !parts.some((part) => part.bbox);
    $('#scene').replaceChildren(...sceneContents(parts, showSelection));
    const expanded = new Set(Array.from(document.querySelectorAll('.card[open]'), (card) => card.id));
    const card = (part) => renderPart(part, expanded.has('part-' + part.id));
    $('#parts').replaceChildren(...parts.map(card));
    $('#removed').hidden = !removed.length;
    $('#removed summary').textContent = `Removed parts (${removed.length})`;
    $('#removed-parts').replaceChildren(...removed.map(card));
    renderPackage();
    renderJob();
}

function positionBox(box, [left, top, right, bottom]) {
    box.style.cssText = `left:${left * 100}%;top:${top * 100}%;width:${(right - left) * 100}%;height:${(bottom - top) * 100}%`;
}

function sceneContents(parts, select) {
    const area = ([x, y, right, bottom]) => (right - x) * (bottom - y);
    const boxes = parts.filter((part) => part.bbox).sort((a, b) => area(b.bbox) - area(a.bbox));
    return [h('img', { src: fileUrl(product.scene), alt: 'Scene', draggable: false }), ...boxes.map((part) => {
        const box = h('button', {
            className: 'box mut', value: part.id, title: part.name, ariaLabel: part.name,
            onclick: () => select(part.id),
        }, h('span', {}, parts.indexOf(part) + 1));
        positionBox(box, part.bbox);
        return box;
    })];
}

function thumbnail(url, title) {
    return h('a', { href: url, target: '_blank' }, h('img', { src: url, alt: title, title, loading: 'lazy' }));
}

function textEditor(value, multiline = false) {
    const el = h(multiline ? 'textarea' : 'input', { value: value ?? '' });
    return { el, read: () => el.value };
}

function numberEditor(value, step = 'any') {
    const el = h('input', { type: 'number', step, value: value ?? '' });
    return { el, read: () => (el.value === '' ? null : Number(el.value)) };
}

function selectEditor(options, value, label = (option) => option) {
    const el = h('select', {}, options.map((option) => h('option', { value: option, textContent: label(option) })));
    el.value = value ?? '';
    return { el, read: () => el.value };
}

function bboxEditor(bbox) {
    const inputs = ['Left', 'Top', 'Right', 'Bottom'].map((label, i) => {
        const input = numberEditor(bbox?.[i]);
        Object.assign(input.el, { min: 0, max: 1 });
        return { ...input, label: h('label', {}, label, input.el) };
    });
    return {
        el: h('fieldset', { className: 'bbox' }, h('legend', {}, 'Bounds (0–1)'), inputs.map((input) => input.label)),
        read: () => inputs.map((input) => input.read()),
        write: (values) => inputs.forEach((input, i) => (input.el.value = values[i])),
    };
}

function colorEditor(value) {
    const editor = selectEditor(Object.keys(meta.palette), value);
    const swatch = h('span', { className: 'swatch' });
    const paint = () => (swatch.style.background = meta.palette[editor.el.value] ?? 'transparent');
    editor.el.addEventListener('change', paint);
    paint();
    return { el: h('span', { className: 'color' }, editor.el, swatch), read: editor.read };
}

function enableDrawing(scene, preview, finish) {
    let start;
    function bounds(event) {
        const { left, top, width, height } = scene.getBoundingClientRect();
        const fraction = (value) => Math.round(Math.max(0, Math.min(1, value)) * 10000) / 10000;
        const x = [start.x, event.clientX].map((x) => fraction((x - left) / width));
        const y = [start.y, event.clientY].map((y) => fraction((y - top) / height));
        if (Math.abs(x[1] - x[0]) * width < 3 || Math.abs(y[1] - y[0]) * height < 3) return null;
        return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)];
    }
    scene.onpointerdown = (event) => {
        if (!event.isPrimary || event.button !== 0) return;
        event.target.setPointerCapture(event.pointerId);
        start = { x: event.clientX, y: event.clientY, id: event.pointerId };
    };
    scene.onpointermove = (event) => {
        if (event.pointerId === start?.id) preview(bounds(event));
    };
    scene.onpointerup = (event) => {
        if (event.pointerId !== start?.id) return;
        const box = bounds(event);
        start = null;
        if (box) finish(box);
        else preview(null);
    };
    scene.onlostpointercapture = (event) => {
        if (event.pointerId !== start?.id) return;
        start = null;
        preview(null);
    };
}

function setupPartForm(scene, parts, save) {
    const form = $('#new-part');
    const list = $('#selection-list');
    const name = h('input', { required: true, placeholder: 'e.g. Polar bear' });
    const description = h('textarea', { rows: 2 });
    const hasBase = parts.some((part) => part.kind === 'base');
    const kind = selectEditor(meta.kinds.filter((kind) => kind !== 'base' || !hasBase), 'figure');
    const color = colorEditor('white');
    const bounds = bboxEditor();
    const outline = h('div', { className: 'outline', hidden: true });
    scene.append(outline);

    function preview(box) {
        const values = box ?? bounds.read();
        const [left, top, right, bottom] = values;
        outline.hidden = (!box && form.hidden) || values.some((v) => v == null || v < 0 || v > 1)
            || left >= right || top >= bottom;
        if (!outline.hidden) positionBox(outline, values);
    }
    function edit(box) {
        const opening = form.hidden;
        form.hidden = false;
        list.hidden = true;
        $('#selection-message').textContent = '';
        if (box) bounds.write(box);
        preview(box);
        if (opening && matchMedia('(pointer: fine)').matches) name.focus({ preventScroll: true });
    }
    function cancel() {
        if (!product.parts.length) return $('#selection').close();
        showSelection();
        $('#add-part').focus();
    }
    form.hidden = true;
    form.replaceChildren(
        h('strong', {}, 'New part'),
        h('label', {}, 'Name', name),
        h('div', { className: 'pair' }, h('label', {}, 'Kind', kind.el), h('label', {}, 'Color', color.el)),
        h('label', {}, 'Description (optional)', description),
        bounds.el,
        h('div', { className: 'actions' },
            h('button', { type: 'button', textContent: 'Cancel', onclick: cancel }),
            h('button', { className: 'primary', textContent: 'Add part' })),
    );
    bounds.el.oninput = () => preview(null);
    form.onsubmit = (event) => {
        event.preventDefault();
        if (outline.hidden) {
            $('#selection-message').textContent = 'Draw a box around an object or enter valid bounds.';
            return;
        }
        save({ name: name.value, description: description.value, kind: kind.read(), color: color.read(), bbox: bounds.read() });
    };
    enableDrawing(scene, preview, edit);
    return edit;
}

function showSelection(selectedId) {
    const dialog = $('#selection');
    const scene = $('#selection-scene');
    const list = $('#selection-list');
    const message = $('#selection-message');
    const { parts, removed } = partGroups();

    function highlight(id) {
        if (!$('#new-part').hidden) return;
        for (const button of dialog.querySelectorAll('.box, .part-name')) {
            button.ariaPressed = String(button.value === id);
        }
        list.querySelector('[aria-pressed=true]')?.scrollIntoView({ block: 'nearest' });
    }

    async function save(data, part) {
        const name = selected;
        message.textContent = 'Saving…';
        dialog.inert = true;
        try {
            const result = part
                ? await api(partPathFor(part), { method: 'PATCH', json: data })
                : await api(productPath() + '/parts', { method: 'POST', json: data });
            await loadProduct();
            if (dialog.open && selected === name) showSelection(result.id);
        } catch (error) {
            console.error(error);
            message.textContent = error.detail ?? error.message;
        } finally {
            dialog.inert = false;
        }
    }

    function row(part, index) {
        const removed = isRemoved(part);
        const action = removed ? 'Restore' : 'Remove';
        const status = removed ? part.statusBeforeDecline ?? 'UNSET' : 'DECLINED';
        return h('div', { className: 'selection-row' },
            removed ? h('span', {}, part.name) : h('button', {
                className: 'part-name', value: part.id, onclick: () => highlight(part.id),
            }, h('span', {}, index + 1), part.name),
            h('button', {
                className: removed ? 'restore' : 'remove', textContent: action, ariaLabel: `${action} ${part.name}`,
                onclick: () => save({ status }, part),
            }));
    }

    scene.replaceChildren(...sceneContents(parts, highlight));
    const edit = setupPartForm(scene, parts, save);
    list.hidden = false;
    list.replaceChildren(
        h('button', { id: 'add-part', className: 'primary', textContent: '+ Add part', onclick: () => edit() }),
        ...parts.map(row),
        ...(removed.length ? [h('strong', {}, 'Removed parts'), ...removed.map(row)] : []),
    );
    message.textContent = '';
    if (!dialog.open) dialog.showModal();
    if (!product.parts.length) edit();
    else highlight(selectedId);
}

function promptEditor(value, template) {
    const { el } = textEditor(value || template, true);
    const reset = h('button', { className: 'reset', textContent: 'Use default', onclick: () => {
        el.value = template;
        el.dispatchEvent(new Event('input', { bubbles: true }));
    } });
    return { el, reset, read: () => el.value === template || !el.value.trim() ? '' : el.value };
}

function partSummary(part) {
    const image = part.reference?.file || part.crop || part.renders?.[0];
    const name = part.name || part.id;
    const status = part.status || 'UNSET';
    return h('summary', {},
        image ? h('img', { src: partFileUrl(part, image), loading: 'lazy', alt: '' }) : h('span', { className: 'initial' }, name[0]),
        h('span', { className: 'identity' }, h('strong', {}, name),
            h('span', { className: 'info' }, `${part.kind} × ${part.count} · ${part.targetSizeMm} mm`)),
        h('span', { className: 'badge ' + status }, status.toLowerCase()),
    );
}

function checkResults(check) {
    if (!check) return null;
    const metrics = {
        Size: check.sizeMm && check.sizeMm.join(' × ') + ' mm',
        Faces: check.faces?.toLocaleString(),
        File: check.fileSizeMb != null && check.fileSizeMb + ' MB',
        Watertight: check.watertight ? 'Yes' : 'No',
        Bodies: check.bodies,
        'Wall (p5)': check.minWallP5Mm + ' mm',
        Contact: check.contactAreaMm2 != null && check.contactAreaMm2 + ' mm²',
        Overhang: check.overhangPct + '%',
    };
    return [
        h('strong', {}, check.passed ? 'Check passed' : 'Check failed'),
        check.failures?.map((reason) => h('p', { className: 'msg' }, reason)),
        h('dl', {}, Object.entries(metrics).filter(([, value]) => value != null && value !== false)
            .map(([key, value]) => h('div', {}, h('dt', {}, key), h('dd', {}, value)))),
    ];
}

function modelFields(editors, field) {
    const { modelVersion, geometryQuality, faceLimit } = editors;
    const limitHint = h('p', { className: 'info' });
    function showLimits() {
        const maximum = meta.maxFaces[modelVersion.read()][geometryQuality.read()];
        Object.assign(faceLimit.el, { min: meta.minFaces, max: maximum });
        limitHint.textContent = `Use ${meta.minFaces}–${maximum.toLocaleString()} faces. Prepare uses the same limit for the STL.`;
    }
    for (const editor of [modelVersion, geometryQuality]) editor.el.addEventListener('input', showLimits);
    showLimits();
    return [
        h('div', { className: 'model-settings' },
            field('modelVersion', 'Tripo version'), field('geometryQuality', 'Geometry quality'), field('faceLimit', 'Face limit')),
        limitHint,
    ];
}

function partSteps(part, field, redoCrop, uploadReference, modelInputs) {
    const { model, check, review } = part;
    const reference = part.reference?.file;
    const info = (text) => h('p', { className: 'info' }, text);
    const download = (file) => file && h('a', { href: partFileUrl(part, file), download: '' }, file);
    const preview = (file, label) => file && h('figure', {},
        thumbnail(partFileUrl(part, file), label), h('figcaption', {}, label));
    return {
        plan: {
            note: `Refresh the name and description of ${part.id} from the scene.`,
            content: [
                field('name', 'Name'), field('description', 'Description'), field('bbox'),
                h('div', { className: 'thumbs' }, preview(part.crop, 'Crop'),
                    h('button', { className: 'mut', textContent: 'Redo crop', onclick: redoCrop })),
            ],
        },
        references: {
            note: 'Generate an image from the scene crop or upload your own.',
            content: [
                field('referencePrompt', 'Reference prompt'),
                h('div', { className: 'thumbs' }, preview(reference, 'Reference')),
                h('label', {}, 'Upload reference', h('input', { type: 'file', accept: 'image/*', onchange: uploadReference })),
            ],
        },
        models: {
            note: 'Tripo generates the model from the reference image. Each run uses credits.',
            requires: !reference && 'Generate or upload a reference image first.',
            content: [modelInputs, download(model?.raw)],
        },
        prepare: {
            note: 'Scale the longest side and prepare the STL.',
            requires: !model?.raw && 'Generate a model first.',
            content: [
                field('targetSizeMm', 'Size (mm)'),
                model?.stl && h('div', { className: 'actions' },
                    h('button', { textContent: 'View 3D', onclick: () => openViewer(part) }), download(model.stl)),
            ],
        },
        check: {
            note: 'Test the mesh and render four views.',
            requires: !model?.stl && 'Prepare an STL first.',
            content: [
                field('minWallMm', 'Minimum wall (mm)'), checkResults(check),
                h('div', { className: 'thumbs' }, part.renders?.map((file) => preview(file, file.split('/').pop().split('.')[0]))),
            ],
        },
        review: {
            note: 'Compare the views with the reference image. You can also set the status manually.',
            requires: (!check?.passed || !part.renders?.length) && 'A passing check and renders are required.',
            content: [
                field('reviewPrompt', 'Review prompt'), info('Keep the JSON output format. The part description is added automatically.'),
                review && h('p', {}, h('strong', {}, review.verdict + ' '), review.notes),
                field('status', 'Status'), part.rejectReason && h('p', { className: 'msg' }, part.rejectReason),
            ],
        },
        package: {
            note: 'Rebuild the ZIP and 3MF files for the entire product.',
            requires: !product.parts.some((item) => item.model?.stl && !['DECLINED', 'REJECTED'].includes(item.status)) && 'No eligible STL files.',
            content: [
                h('div', { className: 'pair' }, field('count', 'Count'), field('color', 'Color')),
                product.package && info(product.package.parts.includes(part.id) ? 'Included in the last package.' : 'Excluded from the last package.'),
            ],
        },
    };
}

function renderPart(part, open) {
    const partPath = partPathFor(part);
    const message = h('span', { className: 'msg', role: 'status' });
    const card = h('details', { className: 'card', id: 'part-' + part.id, open }, partSummary(part));
    const values = { ...meta.modelDefaults, faceLimit: meta.faceBudgets[part.kind], minWallMm: meta.minWallMm, ...part };
    const draft = { ...values, ...drafts.get(partPath) };
    const editors = {
        name: textEditor(draft.name),
        description: textEditor(draft.description, true),
        bbox: bboxEditor(draft.bbox),
        referencePrompt: promptEditor(draft.referencePrompt, meta.prompts[part.kind === 'base' ? 'base_image' : 'reference_image']),
        modelVersion: selectEditor(Object.keys(meta.maxFaces), draft.modelVersion, (version) => 'HD ' + version.split('-')[0]),
        geometryQuality: selectEditor(Object.keys(meta.maxFaces[draft.modelVersion]), draft.geometryQuality, (key) => key === 'detailed' ? 'Detailed' : 'Standard'),
        faceLimit: numberEditor(draft.faceLimit, '1'),
        targetSizeMm: numberEditor(draft.targetSizeMm, '1'),
        minWallMm: numberEditor(draft.minWallMm),
        reviewPrompt: promptEditor(draft.reviewPrompt, meta.prompts.review_models),
        status: selectEditor(meta.statuses, draft.status),
        count: numberEditor(draft.count, '1'),
        color: colorEditor(draft.color),
    };

    function field(key, label) {
        const { el, reset } = editors[key];
        if (!label) return el;
        const control = el.querySelector('select') ?? el;
        control.id = part.id + '-' + key;
        return h('div', { className: 'field' },
            h('header', {}, h('label', { htmlFor: control.id }, label), reset), el);
    }

    function trackChanges() {
        const changes = Object.fromEntries(Object.entries(editors)
            .map(([key, editor]) => [key, editor.read()])
            .filter(([key, value]) => JSON.stringify(value) !== JSON.stringify(values[key] ?? '')));
        const dirty = Object.keys(changes).length > 0;
        if (dirty) drafts.set(partPath, changes);
        else drafts.delete(partPath);
        message.textContent = '';
        if (card.classList.contains('dirty') === dirty) return;
        card.classList.toggle('dirty', dirty);
        renderJob();
    }

    async function save(cropOnly = false) {
        const changes = cropOnly ? { bbox: editors.bbox.read() } : drafts.get(partPath);
        if (!changes) return;
        try {
            await api(partPath, { method: 'PATCH', json: changes });
        } catch (error) {
            if (error.status !== 422) throw error;
            message.textContent = error.detail;
            return;
        }
        Object.assign(values, changes);
        trackChanges();
        await loadProduct();
    }

    async function uploadReference(event) {
        const [file] = event.target.files;
        if (!file) return;
        await api(`${partPath}/reference`, { method: 'PUT', file });
        await loadProduct();
    }

    async function redo(sequence, cascade) {
        if (sequence.includes('models') && !confirm(`${part.name} · ${sequence.join(' → ')}\n\n${MODELS_REDO_WARNING}`)) return;
        const query = new URLSearchParams({ step: sequence[0] });
        if (cascade) query.set('cascade', 'true');
        setJob(await api(`${partPath}/redo?${query}`, { method: 'POST' }));
        if (job.state !== 'running') await loadProduct();
    }

    const steps = partSteps(part, field, () => save(true), uploadReference, modelFields(editors, field));
    const sections = meta.steps.map((step, index) => {
        const { note, content, requires } = steps[step];
        const blocked = part.status === 'DECLINED' && step !== 'package' ? 'Part declined.' : requires;
        const actions = ['Redo', 'Redo from here'].map((label, i) => {
            const cascade = i === 1;
            const sequence = cascade ? meta.steps.slice(index) : [step];
            const title = sequence.join(' → ');
            return h('button', {
                className: blocked ? 'redo blocked' : 'redo', disabled: !!blocked, textContent: label,
                title, ariaLabel: `${label} · ${title}`, onclick: () => redo(sequence, cascade),
            });
        });
        return h('section', { className: 'step' },
            h('div', { className: 'step-title' },
                h('h3', {}, h('span', {}, index + 1), step),
                h('p', { className: 'info' }, note),
                h('div', { className: 'actions redo-actions' }, actions),
                blocked && h('p', { className: 'info' }, blocked)),
            h('div', { className: 'step-body' }, content),
        );
    });
    card.classList.toggle('dirty', drafts.has(partPath));
    card.append(h('div', { oninput: trackChanges }, sections,
        h('div', { className: 'actions part-footer' }, message,
            h('button', { textContent: 'Collapse', onclick: () => {
                card.open = false;
                card.querySelector('summary').focus();
            } }),
            h('button', { className: 'primary mut', textContent: 'Save changes', onclick: () => save() }),
        ),
    ));
    card.querySelectorAll('input, textarea, select, .reset').forEach((el) => el.classList.add('mut'));
    return card;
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
    container.replaceChildren(renderer.domElement);

    const controls = new OrbitControls(camera, renderer.domElement);
    const render = () => renderer.render(scene, camera);
    controls.addEventListener('change', render);
    const observer = new ResizeObserver(() => {
        camera.aspect = container.clientWidth / container.clientHeight;
        camera.zoom = Math.min(1, camera.aspect);
        camera.updateProjectionMatrix();
        renderer.setSize(container.clientWidth, container.clientHeight, false);
        render();
    });
    observer.observe(container);

    $('#viewer').addEventListener('close', () => {
        observer.disconnect();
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
    history.pushState(null, '', '#' + encodeURIComponent(name));
    await loadProducts();
}

function renderRunControls() {
    const options = () => meta.steps.map((step) => h('option', { value: step, textContent: step }));
    $('#from').replaceChildren(...options());
    $('#to').replaceChildren(...options());
    $('#to').value = meta.steps.at(-1);
    $('#from').onchange = () => {
        const first = $('#from').selectedIndex;
        const to = $('#to');
        for (const option of to.options) option.disabled = option.index < first;
        if (to.selectedIndex < first) to.selectedIndex = first;
    };
    $('#reviews').replaceChildren(...meta.reviews.map((review) => h('label', {}, h('input', { type: 'checkbox', value: review }), ` ${review}`)));
}

async function init() {
    window.addEventListener('unhandledrejection', (event) => showError(event.reason));
    window.addEventListener('error', (event) => showError(event.error ?? event.message));
    $('#error').onclick = () => ($('#error').hidden = true);
    $('#viewer-close').onclick = () => $('#viewer').close();
    $('#select-parts').onclick = () => showSelection();
    $('#selection-done').onclick = () => $('#selection').close();
    $('#new-product').onsubmit = createProduct;
    $('#start').onclick = startJob;
    $('#continue').onclick = async () => setJob(await api('/api/job/continue', { method: 'POST' }));
    $('#stop').onclick = async () => setJob(await api('/api/job/stop', { method: 'POST' }));

    [meta, job] = await Promise.all([api('/api/meta'), api('/api/job')]);
    renderRunControls();
    renderJob();
    window.addEventListener('hashchange', selectProduct);
    setTimeout(pollLoop, POLL_MS);
    await loadProducts();
}

init();
