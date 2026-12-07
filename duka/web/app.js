(function () {
    'use strict';

    const RING = 2 * Math.PI * 56;
    const SVG_NS = 'http://www.w3.org/2000/svg';
    const SOURCES = {
        'voice-typed': 'VOICE NOTE, TYPED TRANSCRIPT',
        'photo-typed': 'PHOTO, TYPED TEXT',
        photo: 'PHOTO, READ BY SIE OCR',
        mpesa: 'M-PESA',
        text: 'TEXT',
    };
    const KINDS = {
        invoiced: 'Invoiced',
        approval: 'Needs approval',
        clarify: 'Asking',
        usual: 'Confirm usual',
        payment_recorded: 'Payment recorded',
        duplicate: 'Duplicate',
        held: 'Held',
        call: 'Call owner',
        hold: 'Out of stock',
        greeting: 'Greeting',
    };
    const OWNER = {
        hold: 'Owner chose hold',
        call: 'Owner chose call',
        approve_partial: 'Owner approved the partial order',
        record: 'Owner recorded the credit',
        assign_sender: 'Owner assigned the payment',
        timeout: 'Timer ended, held by default',
    };

    const state = { data: null, scenarios: [], selected: null, offset: 0, busy: false, logLength: 0 };
    const seen = {};
    let toastTimer = null;

    const $ = (id) => document.getElementById(id);

    const el = (tag, props, kids) => {
        const node = document.createElement(tag);
        for (const [key, value] of Object.entries(props || {})) {
            if (key === 'class') node.className = value;
            else if (key === 'text') node.textContent = value;
            else if (key.startsWith('on')) node.addEventListener(key.slice(2), value);
            else node.setAttribute(key, value);
        }
        for (const kid of [].concat(kids || [])) if (kid) node.appendChild(kid);
        return node;
    };

    const kes = (value) => 'KES ' + Number(value).toLocaleString('en-US', { maximumFractionDigits: 2 });

    const once = (name, signature, build) => {
        if (seen[name] === signature) return false;
        seen[name] = signature;
        build();
        return true;
    };

    const toast = (message) => {
        const node = $('toast');
        node.textContent = message;
        node.classList.add('show');
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => node.classList.remove('show'), 3200);
    };

    const call = async (url, body) => {
        const options = body === undefined ? {} : {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(body),
        };
        const response = await fetch(url, options);
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || 'Request failed');
        return payload;
    };

    const ringSvg = () => {
        const svg = document.createElementNS(SVG_NS, 'svg');
        svg.setAttribute('viewBox', '0 0 140 140');
        const make = (id, color) => {
            const circle = document.createElementNS(SVG_NS, 'circle');
            circle.setAttribute('cx', '70');
            circle.setAttribute('cy', '70');
            circle.setAttribute('r', '56');
            circle.setAttribute('fill', 'none');
            circle.setAttribute('stroke', color);
            circle.setAttribute('stroke-width', '8');
            if (id) {
                circle.setAttribute('id', id);
                circle.setAttribute('stroke-linecap', 'round');
                circle.setAttribute('stroke-dasharray', String(RING));
                circle.setAttribute('stroke-dashoffset', '0');
                circle.setAttribute('transform', 'rotate(-90 70 70)');
            }
            return circle;
        };
        svg.appendChild(make(null, '#16264f'));
        svg.appendChild(make('ring-progress', '#2563eb'));
        return svg;
    };

    const selectedEntry = () => {
        const log = state.data.log;
        if (!log.length) return null;
        return log.find((entry) => entry.id === state.selected) || log[log.length - 1];
    };

    const renderDecision = () => {
        const cards = state.data.cards.slice().sort((a, b) => a.expires_at - b.expires_at);
        const signature = JSON.stringify(cards.map((card) => card.id));
        once('decision', signature, () => {
            const root = $('decision');
            root.replaceChildren();
            if (!cards.length) {
                const ring = el('div', { class: 'ring-wrap ring-idle' }, [
                    ringSvg(),
                    el('div', { class: 'ring-label' }, [
                        el('div', { class: 'ring-number', text: 'Clear' }),
                    ]),
                ]);
                const progress = ring.querySelector('#ring-progress');
                progress.setAttribute('stroke-dashoffset', String(RING));
                root.appendChild(ring);
                root.appendChild(el('div', { class: 'decision-copy' }, [
                    el('div', { class: 'eyebrow blue', text: 'NO DECISION PENDING' }),
                    el('h2', { text: 'The desk is clear' }),
                    el('p', { class: 'muted', text: 'Orders and payments inside the rules are handled automatically. Anything that would commit money beyond them waits here for you.' }),
                ]));
                return;
            }
            const card = cards[0];
            const buttons = card.options.map((option) => {
                const primary = /^(approve|record|assign)/.test(option.key);
                return el('button', {
                    class: 'btn ' + (primary ? 'primary' : 'ghost'),
                    type: 'button',
                    'data-action': option.key,
                    text: option.label,
                    onclick: () => decide(card.id, option.key),
                });
            });
            const waiting = cards.length - 1;
            root.appendChild(el('div', { class: 'ring-wrap' }, [
                ringSvg(),
                el('div', { class: 'ring-label' }, [
                    el('div', { class: 'ring-number', id: 'ring-number', text: '--' }),
                    el('div', { class: 'ring-caption', text: 'seconds left' }),
                ]),
            ]));
            root.appendChild(el('div', { class: 'decision-copy' }, [
                el('div', { class: 'eyebrow blue', text: 'DECISION WINDOW OPEN' }),
                el('h2', { text: card.title }),
                el('p', { class: 'muted', text: card.detail }),
                el('p', { class: 'muted', text: 'If you do nothing, the default is ' + card.default_action + ' when the timer ends.' }),
                el('div', { class: 'actions' }, buttons),
                waiting ? el('div', { class: 'eyebrow queue-note', text: waiting + ' MORE WAITING' }) : null,
            ]));
        });
        tick();
    };

    const tick = () => {
        if (!state.data) return;
        const cards = state.data.cards.slice().sort((a, b) => a.expires_at - b.expires_at);
        const number = $('ring-number');
        const progress = $('ring-progress');
        if (!cards.length || !number || !progress) return;
        const card = cards[0];
        const total = Math.max(1, (card.expires_at - card.created_at) / 1000);
        const remaining = Math.max(0, (card.expires_at - (Date.now() + state.offset)) / 1000);
        number.textContent = String(Math.ceil(remaining));
        progress.setAttribute('stroke-dashoffset', String(RING * (1 - remaining / total)));
    };

    const decide = async (cardId, action) => {
        for (const button of document.querySelectorAll('#decision button')) button.disabled = true;
        try {
            const result = await call('api/card/' + cardId + '/resolve', { action });
            state.selected = result.entry.id;
        } catch (error) {
            toast(error.message);
            for (const button of document.querySelectorAll('#decision button')) button.disabled = false;
        }
        await refresh();
    };

    const bubbleHead = (who, chips) => el('div', { class: 'bubble-head' }, [
        el('span', { class: 'who', text: who }),
    ].concat(chips));

    const renderLog = () => {
        const log = state.data.log;
        const current = selectedEntry();
        const signature = JSON.stringify([log.map((entry) => entry.id), current && current.id]);
        const root = $('log');
        const nearBottom = root.scrollHeight - root.scrollTop - root.clientHeight < 60;
        once('log', signature, () => {
            root.replaceChildren();
            if (!log.length) {
                root.appendChild(el('div', { class: 'empty', text: 'No messages yet. Pick a demo case below or type one.' }));
                return;
            }
            for (const entry of log) {
                const parts = [];
                if (entry.text !== null) {
                    parts.push(el('div', { class: 'bubble in' }, [
                        bubbleHead(entry.customer_name, [
                            el('span', { class: 'chip', text: SOURCES[entry.source] || 'TEXT' }),
                            el('span', { class: 'chip', text: entry.at }),
                        ]),
                        el('div', { text: entry.text }),
                    ]));
                } else {
                    parts.push(el('div', { class: 'system', text: OWNER[entry.owner_action] || 'Owner action' }));
                }
                parts.push(el('div', { class: 'bubble out' + (entry.guard_ok ? '' : ' blocked') }, [
                    bubbleHead('Agent', [
                        el('span', { class: 'chip blue', text: KINDS[entry.kind] || entry.kind }),
                        el('span', { class: 'chip ' + (entry.guard_ok ? 'blue' : 'orange'), text: entry.guard_ok ? 'guard passed' : 'guard blocked' }),
                    ]),
                    el('div', { text: entry.reply }),
                ]));
                root.appendChild(el('div', {
                    class: 'entry' + (current && current.id === entry.id ? ' selected' : ''),
                    onclick: () => { state.selected = entry.id; renderAll(); },
                }, parts));
            }
            if (nearBottom || log.length > state.logLength) root.scrollTop = root.scrollHeight;
            state.logLength = log.length;
        });
    };

    const renderQuick = () => {
        const current = selectedEntry();
        const open = current && current.kind === 'usual' && current.customer_id === $('customer').value;
        const options = open ? ['yes', 'ndio'] : [];
        once('quick', JSON.stringify(options), () => {
            const root = $('quick');
            root.replaceChildren();
            for (const word of options) {
                root.appendChild(el('button', {
                    class: 'chip-btn', type: 'button', text: 'Reply: ' + word,
                    onclick: () => send($('customer').value, word, 'text'),
                }));
            }
        });
    };

    const fill = (used) => {
        const node = el('div');
        node.style.width = Math.min(100, used * 100).toFixed(1) + '%';
        return node;
    };

    const renderCustomers = () => {
        const signature = JSON.stringify(state.data.customers);
        once('customers', signature, () => {
            const root = $('customers');
            root.replaceChildren();
            for (const customer of state.data.customers) {
                const used = Math.max(0, customer.balance) / customer.limit;
                root.appendChild(el('div', { class: 'customer' }, [
                    el('div', { class: 'customer-top' }, [
                        el('span', { class: 'customer-name', text: customer.name }),
                        el('span', { class: 'customer-amount', text: kes(customer.balance) + ' / ' + kes(customer.limit) }),
                    ]),
                    el('div', { class: 'bar' + (used > 0.85 ? ' hot' : '') }, [fill(used)]),
                ]));
            }
        });
    };

    const renderTrace = () => {
        const current = selectedEntry();
        const signature = JSON.stringify(current ? [current.id, current.trace] : null);
        once('trace', signature, () => {
            const root = $('trace');
            root.replaceChildren();
            $('trace-kind').textContent = current ? (KINDS[current.kind] || current.kind) : '';
            if (!current) {
                root.appendChild(el('li', { text: 'Nothing yet' }));
                return;
            }
            for (const step of current.trace) root.appendChild(el('li', { text: step }));
        });
    };

    const renderSie = () => {
        const events = state.data.sie;
        const live = events.filter((event) => event.cached < event.items).length;
        $('sie-chip').textContent = 'SIE live calls ' + live;
        once('sie', JSON.stringify(events.map((event) => event.ts)), () => {
            const root = $('sie');
            root.replaceChildren();
            if (!events.length) {
                root.appendChild(el('div', { class: 'empty', text: 'No calls yet.' }));
                return;
            }
            for (const event of events.slice(0, 12)) {
                const isLive = event.cached < event.items;
                root.appendChild(el('div', { class: 'sie-row' }, [
                    el('span', { class: 'sie-op', text: event.op }),
                    el('span', { class: 'sie-model', text: event.model }),
                    el('span', { class: 'sie-meta', text: event.items + ' items, ' + event.ms + ' ms' }),
                    el('span', { class: 'sie-flag ' + (isLive ? 'live' : 'cache'), text: isLive ? 'live' : 'cache' }),
                ]));
            }
        });
    };

    const renderCustomerSelect = () => {
        const select = $('customer');
        once('select', JSON.stringify(state.data.customers.map((customer) => customer.id)), () => {
            const previous = select.value;
            select.replaceChildren();
            for (const customer of state.data.customers) {
                select.appendChild(el('option', { value: customer.id, text: customer.name + ' (' + customer.language + ')' }));
            }
            if (previous) select.value = previous;
        });
    };

    const renderAll = () => {
        if (!state.data) return;
        renderCustomerSelect();
        renderCustomers();
        renderDecision();
        renderLog();
        renderQuick();
        renderTrace();
        renderSie();
    };

    const refresh = async () => {
        try {
            state.data = await call('api/state');
            state.offset = state.data.now - Date.now();
            renderAll();
        } catch (error) {
            toast('Cannot reach the desk server. Open this page from the server address, not as a file.');
        }
    };

    const send = async (customerId, text, source) => {
        if (state.busy || !text.trim()) return;
        state.busy = true;
        $('send').disabled = true;
        try {
            const result = await call('api/message', { customer_id: customerId, text, source });
            state.selected = result.entry.id;
            $('text').value = '';
        } catch (error) {
            toast(error.message);
        }
        state.busy = false;
        $('send').disabled = false;
        await refresh();
    };

    const sendPhoto = async (customerId, data) => {
        if (state.busy) return;
        state.busy = true;
        $('send').disabled = true;
        $('attach').disabled = true;
        toast('Reading the photo. The first read can take a minute.');
        try {
            const result = await call('api/photo', { customer_id: customerId, image: data });
            state.selected = result.entry.id;
        } catch (error) {
            toast(error.message);
        }
        state.busy = false;
        $('send').disabled = false;
        $('attach').disabled = false;
        await refresh();
    };

    const attachPhoto = () => {
        const input = $('photo');
        const file = input.files[0];
        input.value = '';
        if (!file) return;
        if (file.size > 4 * 1024 * 1024) {
            toast('That photo is larger than 4 MB');
            return;
        }
        const reader = new FileReader();
        reader.onload = () => sendPhoto($('customer').value, String(reader.result).split(',')[1] || '');
        reader.readAsDataURL(file);
    };

    const renderScenarios = () => {
        const root = $('scenarios');
        root.replaceChildren();
        for (const scenario of state.scenarios) {
            root.appendChild(el('button', {
                class: 'chip-btn', type: 'button', text: scenario.title,
                onclick: () => {
                    $('customer').value = scenario.customer_id;
                    $('text').value = scenario.text;
                    send(scenario.customer_id, scenario.text, scenario.source);
                },
            }));
        }
    };

    const start = async () => {
        $('send').addEventListener('click', () => send($('customer').value, $('text').value, 'text'));
        $('text').addEventListener('keydown', (event) => {
            if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) send($('customer').value, $('text').value, 'text');
        });
        $('attach').addEventListener('click', () => $('photo').click());
        $('photo').addEventListener('change', attachPhoto);
        $('customer').addEventListener('change', () => { seen.quick = null; renderQuick(); });
        $('reset').addEventListener('click', async () => {
            await call('api/reset', {});
            state.selected = null;
            state.logLength = 0;
            for (const key of Object.keys(seen)) delete seen[key];
            await refresh();
        });
        try {
            state.scenarios = await call('api/scenarios');
            renderScenarios();
        } catch (error) {
            toast('Cannot load demo cases');
        }
        await refresh();
        setInterval(refresh, 800);
        setInterval(tick, 200);
    };

    start();
})();
