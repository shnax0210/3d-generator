async page => {
    const names = ['test-product', 'another-long-product-name', 'third-product'];
    const viewport = page.viewportSize();
    await page.route('**/api/products', route => route.fulfill({ json: names }));
    await page.route('**/api/products/*', route => route.fulfill({
        json: { product: { scene: 'scene.png', parts: [{ id: 'base', bbox: [0, 0, 1, 1] }] }, summary: '' },
    }));
    await page.route('**/files/**', route => route.fulfill({ contentType: 'image/svg+xml', body: '<svg xmlns="http://www.w3.org/2000/svg"/>' }));
    await page.route('**/api/job', route => route.fulfill({
        json: { state: 'waiting', product: names[0], log: Array(100).fill('x'.repeat(200)) },
    }));
    try {
        await page.goto(page.url().split('#')[0]);
        await page.locator('#workspace').waitFor();
        for (const width of [320, 390, 740, 768, 1031, 1440]) {
            await page.setViewportSize({ width, height: 820 });
            const overflow = await page.evaluate(() => [...document.querySelectorAll('html, #products a, .card, .pipeline')]
                .some(el => el.scrollWidth > el.clientWidth + 1));
            if (overflow) throw Error('Layout overflow at ' + width);
        }
        if (await page.isEnabled('#start') || await page.isDisabled('#continue')) throw Error('Invalid review controls');
        await page.selectOption('#to', 'plan');
        await page.selectOption('#from', 'models');
        if (await page.inputValue('#to') !== 'models') throw Error('Invalid step range');
        await page.check('#boxes');
        await page.locator('.box').waitFor();
        await page.getByText(names[1], { exact: true }).click();
        await page.locator('#workspace .redo:disabled').waitFor();
        await page.goBack();
        await page.locator('#workspace .redo:enabled').waitFor();
    } finally {
        await page.unrouteAll();
        if (viewport) await page.setViewportSize(viewport);
        await page.reload();
    }
}
