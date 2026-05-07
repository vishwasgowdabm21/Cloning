const pptxgen = require("pptxgenjs");
const path = require("path");

async function createDeck() {
    let pres = new pptxgen();
    pres.layout = "LAYOUT_16x9";
    pres.author = "Pixora";
    pres.title = "Tradeface — Creative Concepts";

    // Minimal palette
    const C = {
        white: "FFFFFF",
        bg: "FAFAFA",        // very light warm gray
        black: "1A1A1A",     // near-black
        gray: "6B6B6B",      // body text
        lightGray: "D0D0D0", // borders, dividers
        vLightGray: "F0F0F0", // card backgrounds
        accent: "C8A04A",    // warm gold — minimal usage
        tagBg: "F5F0E6",     // warm cream for tags
        tagText: "8B7730",   // dark gold for tag text
        cardBorder: "E8E8E8",
    };

    const H = "Arial";  // closest to Helvetica universally
    const B = "Calibri"; // clean body

    // ===== SLIDE 1: TITLE =====
    let s1 = pres.addSlide();
    s1.background = { color: C.white };

    s1.addText("TRADEFACE", {
        x: 0.8, y: 1.5, w: 8.4, h: 0.4,
        fontSize: 12, fontFace: H, color: C.gray,
        charSpacing: 6, margin: 0
    });

    s1.addText("Creative Concepts", {
        x: 0.8, y: 2.0, w: 8.4, h: 1.0,
        fontSize: 42, fontFace: H, color: C.black,
        bold: true, margin: 0
    });

    // Thin divider
    s1.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 3.2, w: 2.0, h: 0.03, fill: { color: C.accent }
    });

    s1.addText("From 25+ customer interviews to campaign direction", {
        x: 0.8, y: 3.5, w: 8.4, h: 0.4,
        fontSize: 14, fontFace: B, color: C.gray, margin: 0
    });

    s1.addText([
        { text: "Pixora  •  February 2025", options: { fontSize: 11, color: C.lightGray } },
    ], { x: 0.8, y: 4.8, w: 8.4, h: 0.4, fontFace: B, margin: 0 });


    // ===== SLIDE 2: THE ASSET PLAN =====
    let s2 = pres.addSlide();
    s2.background = { color: C.white };

    s2.addText("The Asset Plan", {
        x: 0.8, y: 0.4, w: 8.4, h: 0.65,
        fontSize: 32, fontFace: H, color: C.black, bold: true, margin: 0
    });
    s2.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 1.05, w: 1.5, h: 0.025, fill: { color: C.accent }
    });

    s2.addText("Three asset groups. Two scripted concepts (pick one). Testimonials already shot.", {
        x: 0.8, y: 1.3, w: 8.4, h: 0.35,
        fontSize: 13, fontFace: B, color: C.gray, margin: 0
    });

    // Three cards
    const cards = [
        { title: "Brand Film", sub: '"Houdu"', lines: ["30-sec emotional film", "NK accent narrator", "One counter, one camera", "Shareable, brand-building"] },
        { title: "OR: The Big Swing", sub: '"The Plan"', lines: ["30-45 sec comic film", "Quick-cut chaos energy", "Needs more production", "Viral / WhatsApp-forward potential"] },
        { title: "Already Done", sub: "Real Voices", lines: ["4-5 testimonial cuts", "Shot during field research", "1 USP per customer", "Performance / retargeting"] },
    ];

    cards.forEach((card, i) => {
        const x = 0.5 + i * 3.15;
        const y = 2.0;
        const w = 2.9;
        const h = 3.0;

        // Card border
        s2.addShape(pres.shapes.RECTANGLE, {
            x, y, w, h,
            fill: { color: C.white },
            line: { color: C.cardBorder, width: 1 }
        });

        // Top accent line
        s2.addShape(pres.shapes.RECTANGLE, {
            x: x, y: y, w: w, h: 0.04, fill: { color: C.accent }
        });

        s2.addText(card.title, {
            x: x + 0.25, y: y + 0.3, w: w - 0.5, h: 0.35,
            fontSize: 16, fontFace: H, color: C.black, bold: true, margin: 0
        });

        s2.addText(card.sub, {
            x: x + 0.25, y: y + 0.7, w: w - 0.5, h: 0.3,
            fontSize: 12, fontFace: B, color: C.accent, italic: true, margin: 0
        });

        // Divider inside card
        s2.addShape(pres.shapes.RECTANGLE, {
            x: x + 0.25, y: y + 1.1, w: w - 0.5, h: 0.01, fill: { color: C.lightGray }
        });

        const lineTexts = card.lines.map((line, li) => ({
            text: line,
            options: { fontSize: 11, color: C.gray, breakLine: li < card.lines.length - 1 }
        }));
        s2.addText(lineTexts, {
            x: x + 0.25, y: y + 1.3, w: w - 0.5, h: 1.5,
            fontFace: B, lineSpacingMultiple: 1.6, margin: 0
        });
    });

    // Footer
    s2.addText("Pick one scripted concept. Testimonials run regardless.", {
        x: 0.8, y: 5.1, w: 8.4, h: 0.3,
        fontSize: 10, fontFace: B, color: C.lightGray, italic: true, margin: 0
    });


    // ===== SLIDE 3: CONCEPT 1 — HOUDU (Overview) =====
    let s3 = pres.addSlide();
    s3.background = { color: C.white };

    s3.addText("CONCEPT 1", {
        x: 0.8, y: 0.3, w: 2, h: 0.3,
        fontSize: 10, fontFace: H, color: C.gray, charSpacing: 4, margin: 0
    });

    s3.addText([
        { text: "Houdu ", options: { fontSize: 36, bold: true, color: C.black, fontFace: H } },
        { text: "(\u0CB9\u0CCC\u0CA6\u0CC1 \u2014 Yes)", options: { fontSize: 16, color: C.gray, fontFace: B, italic: true } },
    ], { x: 0.8, y: 0.6, w: 8.4, h: 0.7, margin: 0 });

    s3.addText("30 seconds  \u2022  Kannada  \u2022  North Karnataka narrator  \u2022  Brand film", {
        x: 0.8, y: 1.25, w: 8.4, h: 0.3,
        fontSize: 11, fontFace: B, color: C.accent, margin: 0
    });

    s3.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 1.65, w: 8.4, h: 0.01, fill: { color: C.lightGray }
    });

    // Two columns
    // LEFT — The Insight
    s3.addText("THE INSIGHT", {
        x: 0.8, y: 1.9, w: 4, h: 0.25,
        fontSize: 9, fontFace: H, color: C.accent, charSpacing: 3, margin: 0
    });

    s3.addText(
        "Kirana stores are the invisible backbone of every Indian life event \u2014 births, deaths, weddings, festivals, daily meals. " +
        "They don\u2019t know Toyota\u2019s \u2018just-in-time\u2019, but they\u2019ve practiced it for generations. " +
        "When Ganesha comes, they stock puja items. When Ramzan arrives, dates appear. " +
        "This isn\u2019t commerce. It\u2019s culture.\n\n" +
        "Tradeface makes sure they never have to say no to any of it.",
        {
            x: 0.8, y: 2.25, w: 4.0, h: 2.8,
            fontSize: 12, fontFace: B, color: C.gray,
            lineSpacingMultiple: 1.5, margin: 0
        }
    );

    // Vertical divider
    s3.addShape(pres.shapes.RECTANGLE, {
        x: 5.1, y: 1.9, w: 0.01, h: 3.2, fill: { color: C.lightGray }
    });

    // RIGHT — The Format
    s3.addText("THE FORMAT", {
        x: 5.4, y: 1.9, w: 4, h: 0.25,
        fontSize: 9, fontFace: H, color: C.accent, charSpacing: 3, margin: 0
    });

    s3.addText([
        { text: "Visual\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "Single top-down camera on a Kirana counter. Two pairs of hands exchanging items. No faces. No multiple locations.\n\n", options: { color: C.gray, fontSize: 11, breakLine: false } },
        { text: "Audio\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "Warm North Karnataka accent narrator. The story lives in the voice. Trust signal hits subconsciously \u2014 they listen before they judge.\n\n", options: { color: C.gray, fontSize: 11, breakLine: false } },
        { text: "Production\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "One location. One counter. One camera. NK narrator recorded separately. Single shoot day.", options: { color: C.gray, fontSize: 11 } },
    ], { x: 5.4, y: 2.25, w: 3.8, h: 3.0, fontFace: B, lineSpacingMultiple: 1.3, margin: 0 });


    // ===== SLIDE 4: CONCEPT 1 — HOUDU (Scene Progression) =====
    let s4 = pres.addSlide();
    s4.background = { color: C.white };

    s4.addText([
        { text: "Houdu", options: { bold: true, italic: true, color: C.accent, fontFace: H } },
        { text: "  \u2014  Scene Progression", options: { color: C.black, fontFace: H } },
    ], { x: 0.8, y: 0.3, w: 8.4, h: 0.5, fontSize: 24, margin: 0 });

    s4.addText("Same counter. Same two hands. The items tell a story of 12 months.", {
        x: 0.8, y: 0.8, w: 8.4, h: 0.3,
        fontSize: 12, fontFace: B, color: C.gray, italic: true, margin: 0
    });

    s4.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 1.2, w: 8.4, h: 0.01, fill: { color: C.lightGray }
    });

    const scenes = [
        { month: "Sankranti", item: "Ellu-Bella, Sugarcane, Peanuts" },
        { month: "Ramzan", item: "Dates, Dry fruits, Vermicelli" },
        { month: "Ugadi", item: "Neem flowers, Jaggery, Raw mango" },
        { month: "Wedding Season", item: "20 kg Rice, 10 kg Dal, Bulk oil" },
        { month: "Ganesh Chaturthi", item: "Modak ingredients, Coconut, Flowers" },
        { month: "Everyday", item: "Atta, Sugar, Tea powder, Soap" },
    ];

    const gridY = 1.4;
    const cW = 2.65;
    const cH = 1.2;
    const gX = 0.2;
    const gY = 0.2;

    scenes.forEach((scene, i) => {
        const col = i % 3;
        const row = Math.floor(i / 3);
        const x = 0.6 + col * (cW + gX);
        const y = gridY + row * (cH + gY);

        s4.addShape(pres.shapes.RECTANGLE, {
            x, y, w: cW, h: cH,
            fill: { color: C.vLightGray },
            line: { color: C.cardBorder, width: 0.5 }
        });

        s4.addText(scene.month.toUpperCase(), {
            x: x + 0.2, y: y + 0.15, w: cW - 0.4, h: 0.25,
            fontSize: 9, fontFace: H, color: C.accent, charSpacing: 2, margin: 0
        });

        s4.addText(scene.item, {
            x: x + 0.2, y: y + 0.45, w: cW - 0.4, h: 0.35,
            fontSize: 11, fontFace: B, color: C.black, margin: 0
        });

        s4.addText("\u2194 hands exchange across counter", {
            x: x + 0.2, y: y + 0.85, w: cW - 0.4, h: 0.2,
            fontSize: 8, fontFace: B, color: C.lightGray, italic: true, margin: 0
        });
    });

    // Arc description
    s4.addShape(pres.shapes.RECTANGLE, {
        x: 0.6, y: 4.15, w: 8.6, h: 0.01, fill: { color: C.lightGray }
    });

    s4.addText([
        { text: "The arc:  ", options: { bold: true, color: C.black, fontSize: 11 } },
        { text: "Items change. Seasons change. The counter stays. The hands stay. NK narrator carries the warmth throughout. End on Tradeface logo + ", options: { color: C.gray, fontSize: 11 } },
        { text: "\u201CHoudu. Yavaglu.\u201D", options: { italic: true, color: C.accent, fontSize: 11 } },
        { text: " (Yes. Always.)", options: { color: C.lightGray, fontSize: 11 } },
    ], { x: 0.8, y: 4.35, w: 8.2, h: 0.5, fontFace: B, margin: 0 });

    // 10-sec cuts note
    s4.addText([
        { text: "Cut-downs:  ", options: { bold: true, color: C.black, fontSize: 10 } },
        { text: "Each season becomes a standalone 10-second ad. Wedding season cut, Ganesh cut, Everyday cut. Same visual language, individual deployment on Meta.", options: { color: C.gray, fontSize: 10 } },
    ], { x: 0.8, y: 4.85, w: 8.2, h: 0.45, fontFace: B, margin: 0 });


    // ===== SLIDE 5: CONCEPT 2 — THE PLAN (Overview) =====
    let s5 = pres.addSlide();
    s5.background = { color: C.white };

    s5.addText("CONCEPT 2", {
        x: 0.8, y: 0.3, w: 2, h: 0.3,
        fontSize: 10, fontFace: H, color: C.gray, charSpacing: 4, margin: 0
    });

    s5.addText("The Plan", {
        x: 0.8, y: 0.6, w: 8.4, h: 0.7,
        fontSize: 36, fontFace: H, color: C.black, bold: true, margin: 0
    });

    s5.addText("30-45 seconds  \u2022  Kannada  \u2022  Comedy / Chaos  \u2022  The ambitious piece", {
        x: 0.8, y: 1.25, w: 8.4, h: 0.3,
        fontSize: 11, fontFace: B, color: C.accent, margin: 0
    });

    s5.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 1.65, w: 8.4, h: 0.01, fill: { color: C.lightGray }
    });

    // LEFT
    s5.addText("THE INSIGHT", {
        x: 0.8, y: 1.9, w: 4, h: 0.25,
        fontSize: 9, fontFace: H, color: C.accent, charSpacing: 3, margin: 0
    });

    s5.addText(
        "Every Kirana owner has lived the 4 AM RMC trip. Bike ride, negotiation, loading, auto back. " +
        "When a customer places a big order, the mental planning starts instantly \u2014 a whole logistics operation in their head. " +
        "The comedy is in the gap between how complicated the old way is and how absurdly simple the new way is.\n\n" +
        "One tap vs. one odyssey.",
        {
            x: 0.8, y: 2.25, w: 4.0, h: 2.8,
            fontSize: 12, fontFace: B, color: C.gray,
            lineSpacingMultiple: 1.5, margin: 0
        }
    );

    // Divider
    s5.addShape(pres.shapes.RECTANGLE, {
        x: 5.1, y: 1.9, w: 0.01, h: 3.2, fill: { color: C.lightGray }
    });

    // RIGHT
    s5.addText("THE FORMAT", {
        x: 5.4, y: 1.9, w: 4, h: 0.25,
        fontSize: 9, fontFace: H, color: C.accent, charSpacing: 3, margin: 0
    });

    s5.addText([
        { text: "Visual\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "Shaun-of-the-Dead style quick cuts. Two guys in a shop debating an elaborate RMC plan. A customer is waiting outside \u2014 forgotten \u2014 while they spiral. Comedy of escalation.\n\n", options: { color: C.gray, fontSize: 11, breakLine: false } },
        { text: "Tone\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "The planning IS the joke. The punchline is the phone. The forgotten customer IS the tension.\n\n", options: { color: C.gray, fontSize: 11, breakLine: false } },
        { text: "Production\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "More setups than Houdu. Quick-cut montage + 2-3 exterior shots for dream sequence. Too good to do poorly \u2014 needs proper execution.", options: { color: C.gray, fontSize: 11 } },
    ], { x: 5.4, y: 2.25, w: 3.8, h: 3.0, fontFace: B, lineSpacingMultiple: 1.3, margin: 0 });


    // ===== SLIDE 6: THE PLAN — SEQUENCE =====
    let s6 = pres.addSlide();
    s6.background = { color: C.white };

    s6.addText([
        { text: "The Plan", options: { bold: true, italic: true, color: C.accent, fontFace: H } },
        { text: "  \u2014  The Sequence", options: { color: C.black, fontFace: H } },
    ], { x: 0.8, y: 0.25, w: 8.4, h: 0.45, fontSize: 22, margin: 0 });

    s6.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 0.75, w: 8.4, h: 0.01, fill: { color: C.lightGray }
    });

    const beats = [
        {
            label: "THE ORDER",
            desc: "Kirana shop. Two guys sitting. Customer #1 walks in: \"Bhaiyya, tomorrow my daughter\u2019s birthday \u2014 10 kg rice, 5 kg sugar, 3L oil, atta, dal...\" Long, complex order. Leaves.",
            time: "0\u20138s"
        },
        {
            label: "THE FIRST PLAN",
            desc: "Guy 1 starts planning aloud. Fast cuts flash on screen: \"4 AM wake up. Bike to Yeshwantpur. Rice from Seema. Oil from Raju...\" Montage of each step. Very Shaun of the Dead. Meanwhile \u2014 Customer #2 walks up outside, waits at the counter. Nobody notices.",
            time: "8\u201315s"
        },
        {
            label: "THE COMPLICATION",
            desc: "Customer #2 shouts: \"Ramesh! 20 kg Basmati for my son\u2019s wedding too!\" Plan falls apart. Guy 1 revises the whole plan \u2014 new stops, new montage, more chaos. Customer #2 is still standing there. Forgotten. Getting visibly irritated.",
            time: "15\u201322s"
        },
        {
            label: "THE BREAK",
            desc: "Customer #2 finally snaps: \"Are you two done?\" Breaks the spiral. Pulls out his own phone. \"Just use this.\" Shows Tradeface. He\u2019s also a Kirana guy \u2014 he\u2019s here because the app doesn\u2019t work on Sundays. Beat. Punchline lands.",
            time: "22\u201330s"
        },
        {
            label: "THE TAG",
            desc: "Evening. Same shop. Tradeface delivery arrives. Everything accounted for. Guy 1 still processing what happened. Logo. Tagline.",
            time: "30\u201335s"
        },
    ];

    const bY = 0.95;
    const bH = 0.82;
    const bGap = 0.06;

    beats.forEach((beat, i) => {
        const y = bY + i * (bH + bGap);

        // Card
        s6.addShape(pres.shapes.RECTANGLE, {
            x: 0.5, y, w: 9.0, h: bH,
            fill: { color: C.vLightGray },
            line: { color: C.cardBorder, width: 0.5 }
        });

        // Time
        s6.addShape(pres.shapes.RECTANGLE, {
            x: 0.7, y: y + 0.15, w: 0.7, h: 0.25,
            fill: { color: C.tagBg }
        });
        s6.addText(beat.time, {
            x: 0.7, y: y + 0.15, w: 0.7, h: 0.25,
            fontSize: 8, fontFace: B, color: C.tagText, align: "center", valign: "middle", margin: 0
        });

        // Label
        s6.addText(beat.label, {
            x: 1.6, y: y + 0.08, w: 7.6, h: 0.22,
            fontSize: 10, fontFace: H, color: C.black, bold: true, charSpacing: 1, margin: 0
        });

        // Desc
        s6.addText(beat.desc, {
            x: 1.6, y: y + 0.32, w: 7.6, h: 0.42,
            fontSize: 9, fontFace: B, color: C.gray, margin: 0, lineSpacingMultiple: 1.2
        });
    });


    // ===== SLIDE 7: CONCEPT 3 — 10 MINUTES =====
    let s7 = pres.addSlide();
    s7.background = { color: C.white };

    s7.addText("CONCEPT 3", {
        x: 0.8, y: 0.3, w: 2, h: 0.3,
        fontSize: 10, fontFace: H, color: C.gray, charSpacing: 4, margin: 0
    });

    s7.addText("10 Minutes", {
        x: 0.8, y: 0.6, w: 8.4, h: 0.7,
        fontSize: 36, fontFace: H, color: C.black, bold: true, margin: 0
    });

    s7.addText("30 seconds  \u2022  Kannada / Hindi  \u2022  Comedy  \u2022  Crossover potential beyond Kirana", {
        x: 0.8, y: 1.25, w: 8.4, h: 0.3,
        fontSize: 11, fontFace: B, color: C.accent, margin: 0
    });

    s7.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 1.65, w: 8.4, h: 0.01, fill: { color: C.lightGray }
    });

    // LEFT
    s7.addText("THE INSIGHT", {
        x: 0.8, y: 1.9, w: 4, h: 0.25,
        fontSize: 9, fontFace: H, color: C.accent, charSpacing: 3, margin: 0
    });

    s7.addText(
        "Every Kirana owner we interviewed is angry about quick commerce. " +
        "\"How can they deliver one coriander leaf in 10 minutes? How is milk 26 rupees?\" " +
        "But here\u2019s the twist \u2014 they USE these apps at home. As consumers, they love the convenience. " +
        "As business owners, they\u2019re stuck in the old world.\n\n" +
        "The irony is the joke. The solution is Tradeface.",
        {
            x: 0.8, y: 2.25, w: 4.0, h: 2.8,
            fontSize: 12, fontFace: B, color: C.gray,
            lineSpacingMultiple: 1.5, margin: 0
        }
    );

    // Divider
    s7.addShape(pres.shapes.RECTANGLE, {
        x: 5.1, y: 1.9, w: 0.01, h: 3.2, fill: { color: C.lightGray }
    });

    // RIGHT
    s7.addText("THE SEQUENCE", {
        x: 5.4, y: 1.9, w: 4, h: 0.25,
        fontSize: 9, fontFace: H, color: C.accent, charSpacing: 3, margin: 0
    });

    s7.addText([
        { text: "Scene 1: Home\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "Kirana guy on his couch. Orders milk on Blinkit. Ding \u2014 delivered. 10 minutes. He smiles. Life is good.\n\n", options: { color: C.gray, fontSize: 11, breakLine: false } },
        { text: "Scene 2: Shop, 4 AM\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "Same guy. Dark. Cold. Riding bike to RMC. Negotiating. Loading bags. Sweating in auto. 3 hours later \u2014 back at shop, exhausted.\n\n", options: { color: C.gray, fontSize: 11, breakLine: false } },
        { text: "Scene 3: The Flip\n", options: { bold: true, color: C.black, fontSize: 12, breakLine: false } },
        { text: "Split screen or cut: his Blinkit notification vs. his 4 AM alarm. Tradeface appears. Orders from his shop. Gets it same day. Now both lives have convenience.", options: { color: C.gray, fontSize: 11 } },
    ], { x: 5.4, y: 2.25, w: 3.8, h: 3.0, fontFace: B, lineSpacingMultiple: 1.3, margin: 0 });

    // Bottom note
    s7.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 5.1, w: 8.4, h: 0.01, fill: { color: C.lightGray }
    });
    s7.addText([
        { text: "Why this crosses over: ", options: { bold: true, color: C.black, fontSize: 10 } },
        { text: "Anyone who uses Blinkit/Swiggy gets the joke. Kirana owners share it because it validates their frustration. Non-Kirana audiences share it because the irony is universal. Doesn\u2019t attack quick commerce \u2014 just highlights the gap.", options: { color: C.gray, fontSize: 10 } },
    ], { x: 0.8, y: 5.2, w: 8.4, h: 0.35, fontFace: B, margin: 0 });


    // ===== SLIDE 8: TESTIMONIALS =====
    let s8 = pres.addSlide();
    s8.background = { color: C.white };

    s8.addText("Already In The Can", {
        x: 0.8, y: 0.4, w: 8.4, h: 0.6,
        fontSize: 28, fontFace: H, color: C.black, bold: true, margin: 0
    });
    s8.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 1.0, w: 1.5, h: 0.025, fill: { color: C.accent }
    });

    s8.addText("4-5 real customer testimonials shot during field research. No additional cost.", {
        x: 0.8, y: 1.15, w: 8.4, h: 0.35,
        fontSize: 12, fontFace: B, color: C.gray, margin: 0
    });

    const testimonials = [
        { usb: "SAME-DAY DELIVERY", quote: "I stopped going to RMC entirely. I order in the morning, it\u2019s here by evening." },
        { usb: "CC RELATIONSHIP", quote: "He calls me when prices drop. He knows my inventory better than I do." },
        { usb: "NEVER CLOSE SHOP", quote: "I don\u2019t have to shut my shop to go buy stock anymore. That changes everything." },
        { usb: "EMERGENCY RELIABILITY", quote: "Customer needs 15 bags for a wedding tomorrow \u2014 Tradeface is the only app I trust." },
    ];

    testimonials.forEach((t, i) => {
        const col = i % 2;
        const row = Math.floor(i / 2);
        const x = 0.5 + col * 4.65;
        const y = 1.8 + row * 1.55;

        s8.addShape(pres.shapes.RECTANGLE, {
            x, y, w: 4.35, h: 1.3,
            fill: { color: C.vLightGray },
            line: { color: C.cardBorder, width: 0.5 }
        });

        // USB tag
        s8.addShape(pres.shapes.RECTANGLE, {
            x: x + 0.2, y: y + 0.15, w: 2.0, h: 0.25,
            fill: { color: C.tagBg }
        });
        s8.addText(t.usb, {
            x: x + 0.2, y: y + 0.15, w: 2.0, h: 0.25,
            fontSize: 7, fontFace: H, color: C.tagText, charSpacing: 2,
            align: "center", valign: "middle", margin: 0
        });

        s8.addText("\u201C" + t.quote + "\u201D", {
            x: x + 0.2, y: y + 0.55, w: 3.9, h: 0.65,
            fontSize: 11, fontFace: B, color: C.gray, italic: true,
            lineSpacingMultiple: 1.3, margin: 0
        });
    });

    // Usage
    s8.addText([
        { text: "Usage:  ", options: { bold: true, color: C.black, fontSize: 10 } },
        { text: "Meta retargeting, landing page social proof, WhatsApp forwards via CC network. Each clip = one reason to trust Tradeface.", options: { color: C.gray, fontSize: 10 } },
    ], { x: 0.8, y: 5.1, w: 8.4, h: 0.3, fontFace: B, margin: 0 });


    // ===== SLIDE 9: WHAT'S NEXT =====
    let s9 = pres.addSlide();
    s9.background = { color: C.white };

    s9.addText("What\u2019s Next", {
        x: 0.8, y: 0.4, w: 8.4, h: 0.6,
        fontSize: 28, fontFace: H, color: C.black, bold: true, margin: 0
    });
    s9.addShape(pres.shapes.RECTANGLE, {
        x: 0.8, y: 1.0, w: 1.5, h: 0.025, fill: { color: C.accent }
    });

    const steps = [
        { date: "THIS WEEK", task: "Pick your concept", detail: "Choose Houdu, The Plan, or 10 Minutes. We script the one you pick." },
        { date: "NEXT 3-4 DAYS", task: "Script + shot list", detail: "Full script with narration, scene directions, and production plan." },
        { date: "WEEK 3", task: "Pre-production", detail: "Location, narrator casting (NK accent), props, crew booking." },
        { date: "WEEK 3-4", task: "Shoot + edit", detail: "One shoot day for the chosen concept. Testimonial edits happen in parallel." },
        { date: "PARALLEL", task: "Testimonial cuts go live", detail: "4-5 clips deployed on Meta while scripted concept is in production." },
    ];

    steps.forEach((step, i) => {
        const y = 1.35 + i * 0.78;

        // Date
        s9.addShape(pres.shapes.RECTANGLE, {
            x: 0.5, y, w: 1.6, h: 0.55,
            fill: { color: C.vLightGray },
            line: { color: C.cardBorder, width: 0.5 }
        });
        s9.addText(step.date, {
            x: 0.5, y, w: 1.6, h: 0.55,
            fontSize: 8, fontFace: H, color: C.accent, charSpacing: 2,
            align: "center", valign: "middle", margin: 0
        });

        // Connector
        if (i < steps.length - 1) {
            s9.addShape(pres.shapes.RECTANGLE, {
                x: 1.23, y: y + 0.55, w: 0.04, h: 0.23, fill: { color: C.lightGray }
            });
        }

        // Content
        s9.addText(step.task, {
            x: 2.3, y: y + 0.02, w: 7, h: 0.28,
            fontSize: 14, fontFace: H, color: C.black, bold: true, margin: 0
        });
        s9.addText(step.detail, {
            x: 2.3, y: y + 0.3, w: 7, h: 0.22,
            fontSize: 11, fontFace: B, color: C.gray, margin: 0
        });
    });

    // Bottom CTA
    s9.addShape(pres.shapes.RECTANGLE, {
        x: 0.5, y: 5.1, w: 9.0, h: 0.35,
        fill: { color: C.tagBg }
    });
    s9.addText([
        { text: "We need from you:  ", options: { bold: true, color: C.black } },
        { text: "Concept pick  \u2022  NK narrator lead (if you have one)  \u2022  Pin-code data for targeting", options: { color: C.gray } },
    ], {
        x: 0.7, y: 5.1, w: 8.6, h: 0.35,
        fontSize: 10, fontFace: B, valign: "middle", margin: 0
    });


    // Output to same directory as script
    const outputPath = path.join(__dirname, "tradeface_concepts_v2.pptx");
    await pres.writeFile({ fileName: outputPath });
    console.log(`Deck created at: ${outputPath}`);
}

createDeck().catch(err => console.error(err));
