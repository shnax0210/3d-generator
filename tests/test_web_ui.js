async page => {
    const names = ['test-product', 'another-long-product-name', 'third-product'];
    const viewport = page.viewportSize();
    const base = {
        id: 'base', name: 'Arctic Landscape', kind: 'base', count: 1, status: 'APPROVED', color: 'blue',
        description: 'Snow', bbox: [0, 0, 1, 1], targetSizeMm: 235, reference: { file: 'reference.png' },
        model: { raw: 'raw.glb', stl: 'model.stl' },
    };
    const bear = { ...base, id: 'bear', kind: 'figure', name: 'Bear', description: 'One bear', reference: null };
    const parts = [base, bear];
    const waiting = { state: 'waiting', product: names[0], log: Array(100).fill('x'.repeat(200)) };
    const steps = [];
    await page.route('**/api/products', route => route.fulfill({ json: names }));
    await page.route('**/api/products/*', route => route.fulfill({
        json: { product: { scene: 'scene.png', parts }, summary: '' },
    }));
    await page.route('**/api/products/*/parts', route => {
        const part = { ...bear, ...route.request().postDataJSON(), id: 'sled', status: 'UNSET', crop: 'crop.png' };
        parts.push(part);
        return route.fulfill({ status: 201, json: part });
    });
    for (const part of parts) {
        await page.route('**/parts/' + part.id, route => {
            const changes = route.request().postDataJSON();
            if (changes.bbox) part.crop = 'crop.png';
            Object.assign(part, changes);
            return route.fulfill({ json: part });
        });
    }
    await page.route('**/parts/base/reference', route => {
        base.reference.file = 'replacement.png';
        return route.fulfill({ json: base });
    });
    await page.route('**/parts/base/redo?*', route => {
        steps.push(new URL(route.request().url()).searchParams.toString());
        return route.fulfill({ json: waiting });
    });
    await page.route('**/files/**', route => route.fulfill({ contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="600"/>' }));
    await page.route('**/api/job', route => route.fulfill({ json: waiting }));
    try {
        await page.goto(page.url().split('#')[0]);
        await page.locator('#workspace').waitFor();
        const card = page.locator('#part-base');
        if (await page.locator('.card[open]').count()) throw Error('A card starts expanded');
        await card.locator('summary').press('Enter');
        const headings = await card.locator('h3').allTextContents();
        if (headings.join() !== '1plan,2references,3models,4prepare,5check,6review,7package') throw Error(headings);
        const plan = card.locator('.step').first();
        await plan.getByLabel('Name').fill('Draft');
        await plan.getByLabel('Left').fill('0.25');
        await plan.getByText('Redo crop').click();
        await plan.locator('img[src*="crop.png"]').waitFor();
        if (base.bbox[0] !== 0.25 || base.name === 'Draft' || await plan.getByLabel('Name').inputValue() !== 'Draft') throw Error('Crop changed unrelated edits');
        await plan.getByLabel('Name').fill(base.name);
        for (const section of await card.locator('.step').all()) {
            if ((await section.locator('.redo').allTextContents()).join() !== 'Redo,Redo from here') throw Error('Missing redo actions');
        }
        for (const width of [320, 390, 740, 768, 1031, 1440]) {
            await page.setViewportSize({ width, height: 820 });
            const overflow = await page.evaluate(() => [...document.querySelectorAll('html, #products a, .card, .step, .pipeline')]
                .some(el => el.scrollWidth > el.clientWidth + 1));
            if (overflow) throw Error('Layout overflow at ' + width);
        }
        await page.locator('#part-bear summary').click();
        const bearCard = page.locator('#part-bear');
        const models = bearCard.locator('.step').filter({ has: page.locator('h3', { hasText: 'models' }) });
        if (await models.locator('textarea').count() || await models.locator('select').count() !== 2) throw Error('Unexpected model inputs');
        if (await models.locator('.redo:enabled').count()) throw Error('Image generation must require a reference');
        await models.getByLabel('Geometry quality').selectOption('detailed');
        const faces = models.getByLabel('Face limit');
        if (await faces.getAttribute('max') !== '5000000') throw Error('Invalid detailed face limit');
        await models.getByLabel('Tripo version').selectOption({ label: 'HD v3.1' });
        if (await faces.getAttribute('max') !== '2000000') throw Error('Invalid HD v3.1 face limit');
        await bearCard.getByText('Save changes').click();
        await bearCard.getByText('Save changes').waitFor({ state: 'hidden' });
        if (bear.geometryQuality !== 'detailed' || bear.modelVersion !== 'v3.1-20260211') throw Error('Model settings did not persist');
        await page.locator('#bear-name').fill('Polar bear');
        await card.getByLabel('Reference prompt').fill('A snowy island');
        await card.getByLabel('Size (mm)').fill('213');
        if (await card.locator('.redo:enabled').count()) throw Error('Can redo with unsaved changes');
        await card.getByLabel('Upload reference').setInputFiles({ name: 'test.png', mimeType: 'image/png', buffer: Buffer.from('mock') });
        await card.locator('summary img[src*="replacement.png"]').waitFor();
        if (await card.getByLabel('Size (mm)').inputValue() !== '213') throw Error('Upload discarded edits');
        await card.getByText('Save changes').click();
        await card.locator('summary').getByText(/213 mm/).waitFor();
        if (!await card.getByLabel('Size (mm)').isVisible() || base.referencePrompt !== 'A snowy island') throw Error('Save failed');
        if (await page.inputValue('#bear-name') !== 'Polar bear') throw Error('Lost draft on another card');
        await card.getByText('Use default').first().click();
        await card.getByText('Save changes').click();
        await card.locator('.redo:enabled').first().waitFor();
        if (base.referencePrompt !== '') throw Error('Prompt reset failed');
        const action = (step, label) => card.locator('.step').filter({ has: page.locator('h3', { hasText: step }) }).getByText(label, { exact: true });
        await page.evaluate(() => { window.warnings = []; window.confirm = message => { window.warnings.push(message); return false; }; });
        await action('models', 'Redo').click();
        for (const step of ['plan', 'references', 'models']) await action(step, 'Redo from here').click();
        for (const [step, label] of [['references', 'Redo'], ['prepare', 'Redo from here']]) {
            await Promise.all([page.waitForResponse('**/redo?step=' + step + '*'), action(step, label).click()]);
        }
        const warnings = await page.evaluate(() => window.warnings);
        if (warnings.length !== 4 || warnings.some(message => !message.includes('credits'))) throw Error('Wrong paid job confirmation');
        if (steps.join() !== 'step=references,step=prepare&cascade=true') throw Error('Unexpected jobs: ' + steps);
        await card.locator('summary').click();
        if (await card.getByLabel('Name').isVisible()) throw Error('Card did not collapse');
        if (await page.isEnabled('#start') || await page.isDisabled('#continue')) throw Error('Invalid review controls');
        await page.selectOption('#to', 'plan');
        await page.selectOption('#from', 'models');
        if (await page.inputValue('#to') !== 'models') throw Error('Invalid step range');
        await page.check('#boxes');
        await page.locator('.box').first().waitFor();
        await page.locator('#scene .box[value=bear]').click({ position: { x: 10, y: 10 } });
        const selection = page.locator('#selection');
        await selection.locator('.part-name[value=bear][aria-pressed=true]').waitFor();
        await selection.getByRole('button', { name: 'Remove Bear' }).click();
        await selection.getByRole('button', { name: 'Restore Bear' }).waitFor();
        if (await page.locator('#parts #part-bear, #scene .box[value=bear]').count()) throw Error('Removed bear is still selected');
        await selection.getByRole('button', { name: 'Restore Bear' }).click();
        await selection.getByRole('button', { name: 'Remove Bear' }).waitFor();
        const scene = selection.locator('.scene');
        const box = await scene.boundingBox();
        await page.mouse.move(box.x + box.width * 0.8, box.y + box.height * 0.6);
        await page.mouse.down();
        await page.mouse.move(box.x + box.width * 0.4, box.y + box.height * 0.2, { steps: 4 });
        await page.mouse.up();
        await selection.getByLabel('Name').fill('Sled');
        await selection.getByLabel('Kind').selectOption('accessory');
        await selection.getByRole('button', { name: 'Add part', exact: true }).click();
        await scene.locator('.box[value=sled]').waitFor();
        const sled = parts.at(-1);
        if (sled.kind !== 'accessory' || sled.bbox.some((v, i) => Math.abs(v - [0.4, 0.2, 0.8, 0.6][i]) > 0.01)) throw Error('Wrong part bounds');
        await page.setViewportSize({ width: 320, height: 680 });
        await selection.locator('#add-part').click();
        if (await selection.evaluate(el => el.scrollWidth > el.clientWidth)) throw Error('Part form overflows');
        await selection.getByText('Cancel').click();
        await selection.getByText('Done').click();
        if (await page.inputValue('#bear-name') !== 'Polar bear' || parts.length !== 3) throw Error('Lost draft or saved a cancelled part');
        await page.setViewportSize({ width: 1440, height: 820 });
        await page.getByText(names[1], { exact: true }).click();
        await card.locator('summary').click();
        await card.locator('.redo:disabled').first().waitFor();
        if (await card.locator('.redo:enabled').count()) throw Error('Can redo on a different product');
        await page.goBack();
        await card.locator('summary').click();
        await card.locator('.redo:enabled').first().waitFor();
        return 'test_web_ui: OK';
    } finally {
        await page.unrouteAll();
        if (viewport) await page.setViewportSize(viewport);
        await page.reload();
    }
}
