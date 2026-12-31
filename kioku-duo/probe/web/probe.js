// The probe's panel, rulers and safe area, drawn over Anki's page in a shadow
// root on <html>. Lengths in "points" are Qt's; k turns them into this page's
// CSS pixels, which differ when the page is zoomed.
(function () {
    "use strict";
    if (window.duoProbe) return;

    const CSS = `
:host { all: initial; }
* { box-sizing: border-box; }
.layer { position: fixed; inset: 0; pointer-events: none; z-index: 2147483000; overflow: hidden; }
.shade { position: absolute; background: rgba(217, 119, 6, .22); }
.region { position: absolute; border: 2px dashed #dc2626; background: rgba(220, 38, 38, .15);
    font: 600 10px system-ui; color: #b91c1c; }
svg { position: absolute; inset: 0; width: 100%; height: 100%; }
svg line { stroke: #7c3aed; stroke-width: 1; }
svg text { font: 600 9px system-ui; fill: #7c3aed; paint-order: stroke;
    stroke: #fff; stroke-width: 3px; }
.panel { position: absolute; pointer-events: auto; overflow: auto; border-radius: 16px;
    background: #fff; color: #111; border: 1px solid #aaa; padding: 12px;
    font: 12px/1.45 system-ui; -webkit-text-size-adjust: 100%; }
.panel h1 { font-size: 15px; margin: 0 0 6px; }
dl { display: grid; grid-template-columns: auto 1fr; gap: 2px 10px; margin: 0 0 8px; }
dt { color: #555; } dd { margin: 0; overflow-wrap: anywhere; }
.buttons { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 8px; }
button { min-height: 44px; padding: 0 14px; border-radius: 22px; border: 0; background: #e5e5e5;
    color: #111; font: 600 13px system-ui; touch-action: manipulation; }
input { width: 100%; min-height: 44px; border-radius: 12px; border: 1px solid #aaa; padding: 0 12px;
    font: 16px system-ui; background: #fff; color: #111; }
.note { color: #166534; font-weight: 600; }
[hidden] { display: none !important; }`;

    let root, shades, ruler, panel, list, note, title, bars, openButton, data = null;
    let closed = false;

    const el = (tag, props, ...kids) => {
        const e = Object.assign(document.createElement(tag), props);
        e.append(...kids);
        return e;
    };
    const button = (text, onclick) => el("button", { type: "button", textContent: text, onclick });
    const round = (n) => Math.round(n * 10) / 10;

    function build() {
        const host = document.createElement("div");
        host.id = "duo-probe";
        root = host.attachShadow({ mode: "open" });
        shades = el("div", {});
        ruler = document.createElementNS("http://www.w3.org/2000/svg", "svg");
        title = el("h1", {});
        list = el("dl", {});
        note = el("div", { className: "note" });
        bars = button("", () => pycmd("duoprobe:bars"));
        openButton = button("Panel", () => { closed = false; draw(); });
        openButton.style.cssText = "position:absolute;pointer-events:auto";
        panel = el("div", { className: "panel" },
            title,
            el("div", { className: "buttons" },
                bars,
                button("Copy all numbers", () => pycmd("duoprobe:copy")),
                button("Read fold and clock", () => pycmd("duoprobe:regions")),
                button("Close panel", () => { closed = true; draw(); })),
            note, list,
            el("input", { type: "text", placeholder: "Tap here to measure the keyboard" }));
        root.append(el("style", { textContent: CSS }),
            el("div", { className: "layer" }, shades, ruler, panel, openButton));
        document.documentElement.append(host);
    }

    // env(safe-area-inset-*) can only be read through an element's style
    function envInsets() {
        const probe = el("div", {});
        probe.style.cssText = "position:fixed;visibility:hidden;padding:"
            + ["top", "right", "bottom", "left"].map((s) => `env(safe-area-inset-${s}, 0px)`).join(" ");
        root.append(probe);
        const s = getComputedStyle(probe);
        const out = [s.paddingTop, s.paddingRight, s.paddingBottom, s.paddingLeft].map(parseFloat);
        probe.remove();
        return out;
    }

    function measure() {
        const html = getComputedStyle(document.documentElement);
        const v = window.visualViewport;
        const media = (q) => window.matchMedia(q).matches;
        pycmd("duoprobe:page:" + JSON.stringify({
            inner: [window.innerWidth, window.innerHeight],
            visual: v ? [v.width, v.height, v.offsetLeft, v.offsetTop, v.scale].map(round) : null,
            dpr: window.devicePixelRatio,
            // as Kioku pads the page: top, right, bottom, left
            padding: [html.paddingTop, html.paddingRight, html.paddingBottom, html.paddingLeft]
                .map(parseFloat),
            env: envInsets(),
            segments: [media("(horizontal-viewport-segments: 2)"), media("(vertical-viewport-segments: 2)")],
            folded: media("(device-posture: folded)"),
            coarse: media("(pointer: coarse)"),
            has: window.CSS && CSS.supports ? CSS.supports("selector(:has(a))") : false,
        }));
    }

    function rows(d) {
        const n = d.now, i = n.ios || {}, p = n.page || {};
        const size = (a) => a ? a.join(" × ") : "?";
        const sides = (a) => a ? `top ${a[0]}, right ${a[1]}, bottom ${a[2]}, left ${a[3]}` : "?";
        const rect = (a) => Array.isArray(a) ? `x ${a[0]}, y ${a[1]}, ${a[2]} × ${a[3]}` : a || "?";
        const out = [
            ["Kioku", `${d.app.CFBundleShortVersionString || "not Kioku"} (${d.app.CFBundleVersion || "?"})`],
            ["Built with", d.app.DTSDKName || "?"],
            ["iOS", `${d.app.ios || "?"}, ${d.app.model || d.app.platform}`],
            ["Window", size(n.window)],
            ["Safe area", sides(n.safe)],
            ["Layout", n.layout[0] + (n.layout[1] ? `, column on the ${n.layout[1]}` : ", no column")],
            ["Page", rect(n.web)],
            ["Rows", `menu ${n.rows.menu}, top bar ${n.rows.top}, bottom bar ${n.rows.bottom}`],
            ["Status bar", rect(i.statusBar)],
            ["Screen", size(n.screen) + (i.mainScreen ? `; main ${rect(i.mainScreen)}` : "")],
            ["In the page", `${size(p.inner)}, zoom ${n.zoom}, size ${n.uiScale}`],
        ];
        if (i.cornerInsets) {
            for (const [axis, insets] of Object.entries(i.cornerInsets)) {
                out.push([`Corners, ${axis}`, sides(insets)]);
            }
        }
        if (n.regions) {
            const found = (n.regions.regions || []).map((r) =>
                `${r.kind}: ${rect(r.frame)}${r.active === false ? " (not active)" : ""}`);
            out.push(["Fold, clock", n.regions.error || found.join("; ") || "none reported"]);
        }
        return out;
    }

    function draw() {
        if (!data || !root) return;
        const n = data.now;
        const k = n.web[2] ? window.innerWidth / n.web[2] : 1;
        const [top, right, bottom, left] = n.safe || [0, 0, 0, 0];
        const [winW, winH] = n.window;
        const box = (x, y, w, h) => // window points to this page
            `left:${(x - n.web[0]) * k}px;top:${(y - n.web[1]) * k}px;width:${w * k}px;height:${h * k}px`;
        const add = (className, x, y, w, h, text) => {
            if (!(w > 0 && h > 0)) return;
            const e = el("div", { className, textContent: text || "" });
            e.style.cssText = box(x, y, w, h);
            shades.append(e);
        };
        shades.replaceChildren();
        add("shade", 0, 0, winW, top);
        add("shade", 0, winH - bottom, winW, bottom);
        add("shade", 0, top, left, winH - top - bottom);
        add("shade", winW - right, top, right, winH - top - bottom);
        for (const r of (n.regions && n.regions.regions) || []) {
            if (r.frame) add("region", ...r.frame, r.kind);
        }

        // rulers in window points: a line every 10, a number every 50
        const lines = [];
        const X = (x) => (x - n.web[0]) * k, Y = (y) => (y - n.web[1]) * k;
        const farX = X(winW), farY = window.innerHeight;
        for (let y = 0; y <= winH; y += 10) {
            const long = y % 50 ? 5 : 11;
            lines.push(`<line x1="0" x2="${long}" y1="${Y(y)}" y2="${Y(y)}"/>`,
                `<line x1="${farX - long}" x2="${farX}" y1="${Y(y)}" y2="${Y(y)}"/>`);
            if (y % 50 === 0) {
                lines.push(`<text x="13" y="${Y(y) + 3}">${y}</text>`,
                    `<text x="${farX - 13}" y="${Y(y) + 3}" text-anchor="end">${y}</text>`);
            }
        }
        for (let x = 0; x <= winW; x += 10) {
            const long = x % 50 ? 5 : 11;
            lines.push(`<line x1="${X(x)}" x2="${X(x)}" y1="${farY - long}" y2="${farY}"/>`);
            if (x % 50 === 0 && x > 0 && x < winW) {
                lines.push(`<text x="${X(x)}" y="${farY - 14}" text-anchor="middle">${x}</text>`);
            }
        }
        ruler.innerHTML = lines.join("");

        const gapL = Math.max(left * k, 34) + 6, gapR = Math.max(right * k, 34) + 6;
        const width = Math.min(window.innerWidth - gapL - gapR, 420);
        panel.style.cssText = `left:${gapL}px;top:10px;width:${width}px;max-height:${window.innerHeight - 40}px`;
        openButton.style.left = `${gapL}px`;
        openButton.style.top = "10px";
        panel.hidden = closed;
        openButton.hidden = !closed;
        title.textContent = `Kioku Duo Probe, reading ${data.number}`;
        bars.textContent = data.bars ? "Hide Anki's bars" : "Show Anki's bars";
        note.textContent = data.note;
        list.replaceChildren(...rows(data).flatMap(([a, b]) =>
            [el("dt", { textContent: a }), el("dd", { textContent: b })]));
    }

    // Python waits until the size is steady, then asks for measure()
    function changed() {
        // Anki sets pycmd a moment after the page has loaded
        if (typeof window.pycmd === "function") pycmd("duoprobe:changed");
        else setTimeout(changed, 50);
    }

    window.duoProbe = {
        measure,
        show(d) {
            data = d;
            draw();
        },
    };

    function start() {
        build();
        window.addEventListener("resize", changed);
        if (window.visualViewport) window.visualViewport.addEventListener("resize", changed);
        changed();
    }
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
    else start();
})();
