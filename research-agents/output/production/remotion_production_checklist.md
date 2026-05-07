# 🎬 "Why Nobody Stopped Jeffrey Epstein" - Remotion Production Checklist

The sous chef has prepped your station. Here is the entire visual map for the video essay, structured specifically for **Remotion**, using a minimalist, audio-first approach (Pursuit of Wonder / Exurb1a style).

## 🗂 Final Asset Directory Structure
```
output/production/assets/
├── reddit/         # The 216 scraped Reddit investigation images
├── generated/      # 16:9 atmospheric plates generated via NVIDIA SD-3
├── cutouts/        # Background-removed subjects for parallax animation
├── maps/           # High-contrast mapping assets
└── text_cards/     # Pre-planned Remotion typography components
```

---

## 📅 Section-by-Section Shot List

### Introduction (0:00 - 2:00)
- **Audio:** "Two hundred people."
- **Visuals:** 
  - `TextCard`: **200 PEOPLE.** (Stark white text on pure black, slow scale up)
  - `Generated`: `ambient_cocktail_party_blurred.png` (Slow Ken Burns zoom in)
- **Audio:** "He needed the pilot... assistants... scientists..."
- **Visuals:**
  - `Reddit`: A selection of four real Reddit investigation images showing flight logs or network connections `[0d50172c16.jpeg, etc.]` (Faded, moody overlays)

### Milgram & The 65% (2:00 - 5:30)
- **Audio:** "...laboratory in Connecticut in 1961."
- **Visuals:**
  - `Generated`: `vintage_lab_panel.png`
- **Audio:** "Sixty-five percent."
- **Visuals:**
  - `TextCard`: **65%** (Bold red on pure black)
- **Audio:** "...sixty-five percent to ten."
- **Visuals:**
  - `TextCard`: **65% → 10%** (Sharp transition animation)

### The Dinner Party & Moral Disengagement (5:30 - 11:30)
- **Audio:** "It's 2011. Jeffrey Epstein's Manhattan townhouse."
- **Visuals:**
  - `Generated`: `manhattan_townhouse_night.png` (Slow upward pan)
- **Audio:** "Les Wexner... called Epstein his 'most loyal friend.'"
- **Visuals:**
  - `Parallax (Remotion)`: 
    - Background: `ambient_boardroom.png`
    - Foreground Cutout: Les Wexner `[cutouts/wexner_cutout.png]`
    - *Animation:* Subtle scale on background, slight pan on foreground (The "Eye-line" trick).
- **Audio:** "Trick two: euphemistic language."
- **Visuals:**
  - `TextCard`: **JANE DOE** filling the screen.

### The Reddit Investigation & The Bystander Effect (11:30 - 16:30)
- **Audio:** "...quit their job to run a website called EpsteinExposed.com. Full-time. No salary."
- **Visuals:**
  - `TextCard`: **FULL TIME. NO SALARY.** (Bold white, filling middle screen)
- **Audio:** "We found twenty-five people who posted more than three times."
- **Visuals:**
  - `TextCard`: **25 PEOPLE.** (Very small font in the center of a black vast screen)
- **Audio:** "Both Bill Clinton and Donald Trump are on the flight logs."
- **Visuals:**
  - `Parallax (Remotion)`:
     - Background: `flight_logs_blurred.png` (from Reddit data)
     - Foreground Cutout 1: Clinton `[cutouts/clinton_cutout.png]` (Left eye-line)
     - Foreground Cutout 2: Trump `[cutouts/trump_cutout.png]` (Right eye-line)

### Banality of Evil (16:30 - 22:00)
- **Audio:** "Hannah Arendt a lot while working on this."
- **Visuals:**
  - `Generated`: `hannah_arendt_vintage.png` 
- **Audio:** "...the banality of evil."
- **Visuals:**
  - `TextCard`: **THE BANALITY OF EVIL** (Serif font, elegant)
- **Audio:** "The pilot was doing his job..."
- **Visuals:**
  - `Map / Sequence`:
    - Clean, dark minimal map showing flights from NY to Little St. James. Slow trajectory animation. `[maps/flight_path_map.png]`

### Conclusion (22:00 - End)
- **Audio:** "One visible 'no' changed the math for everyone."
- **Visuals:**
  - `Generated`: `empty_dinner_chair.png`
- **Audio:** "What are you continuing right now?"
- **Visuals:**
  - `TextCard`: **WHAT ARE YOU CONTINUING RIGHT NOW?** (Fade to black)

---

## 🛠 Required Remotion React Components to Build

To prepare for editing, set up these reusable components in your Remotion project:
1. **`<CinematicText text="..." size="large|small" color="..." />`**: Hard cuts for phrases like "FULL TIME. NO SALARY."
2. **`<KenBurnsBackground src="..." speed={0.05} />`**: For the 16:9 generated plates to give them slow, breathing life.
3. **`<EyeLineParallax background="{...}" subject="{...}" direction="left|right" />`**: For the specific photo cutouts. Takes a background plate and a foreground `.png` with a transparent background, scaling them in opposite directions to create 3D depth.
4. **`<MapTrajectory from="{...}" to="{...}" />`**: To trace lines across the provided map assets.

---

## 🧑‍🍳 Sous Chef Action Plan
1. ✅ Script rewritten for audio-first delivery.
2. ✅ Production checklist & visual map created.
3. 🔄 **Generating 16:9 Plates using NVIDIA NIM API** (Not Gemini!).
4. 🔄 **Extracting & Removing Backgrounds** (`rembg`) for key figures (Epstein, Wexner, etc.) to use in the `<EyeLineParallax>` component.
5. 🔄 **Generating Maps & Diagram Assets** for Remotion composition.

*I am now launching the NVIDIA APIs and background removal scripts to physically populate the `/assets` folders with correctly formatted 16:9 images and transparent cutouts.*
