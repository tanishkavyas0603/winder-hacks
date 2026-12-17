from schemas import IngredientItem, RecipeOutput, RecipeStep


DEMO_JOB_ID = "demo-gajar-halwa"

DEMO_SVG_FRAMES: dict[int, tuple[str, str, str, str]] = {
    1: (
        "#C85A32",
        "#F6DFB7",
        "00:08 · Ghee & Gajar Saute",
        "Glossy orange strands glistening in 2 tbsp melted ghee",
    ),
    2: (
        "#E07A2F",
        "#FFF3DC",
        "00:24 · Milk Simmer Stage",
        "Carrots submerged in gently bubbling creamy milk",
    ),
    3: (
        "#B84522",
        "#F9DFC4",
        "00:46 · 80% Milk Reduced",
        "Thickened texture; wooden spatula leaves a clear trail",
    ),
    4: (
        "#9B2F18",
        "#F3B879",
        "01:02 · Sugar Gloss & Release",
        "Deep crimson sheen as sugar melts & releases moisture",
    ),
    5: (
        "#822614",
        "#F5E4C8",
        "01:18 · Mawa & Elaichi Fold",
        "Crumbled khoya speckles melting into rich halwa base",
    ),
    6: (
        "#6D1D0F",
        "#F8E6C3",
        "01:34 · Ghee Shine & Garnish",
        "Halwa pulls cleanly from kadhai sides with toasted nuts",
    ),
}


def render_demo_frame_svg(step_num: int) -> str:
    accent, cream, label, subtitle = DEMO_SVG_FRAMES.get(
        step_num,
        ("#C85A32", "#FAF6EE", f"Step {step_num}", "Visual cooking checkpoint"),
    )
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" width="640" height="360">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0%" stop-color="#221814"/>
      <stop offset="100%" stop-color="#3D2920"/>
    </linearGradient>
    <radialGradient id="pan" cx="50%" cy="48%" r="45%">
      <stop offset="0%" stop-color="{accent}"/>
      <stop offset="70%" stop-color="#7B2814"/>
      <stop offset="100%" stop-color="#2A1914"/>
    </radialGradient>
  </defs>
  <rect width="640" height="360" fill="url(#bg)"/>
  <circle cx="320" cy="175" r="128" fill="#18110E" stroke="#6E5A4F" stroke-width="6"/>
  <circle cx="320" cy="175" r="112" fill="url(#pan)"/>
  <ellipse cx="290" cy="145" rx="52" ry="26" fill="{cream}" opacity="0.22"/>
  <path d="M230 185 Q280 140 340 180 T420 165" stroke="{cream}" stroke-width="5" stroke-linecap="round" fill="none" opacity="0.45"/>
  <path d="M245 205 Q300 170 365 205" stroke="#E8A435" stroke-width="4" stroke-linecap="round" fill="none" opacity="0.6"/>
  <rect x="20" y="20" width="248" height="34" rx="17" fill="#FAF6EE" opacity="0.94"/>
  <text x="36" y="42" font-family="monospace" font-size="14" font-weight="bold" fill="#221814">{label}</text>
  <rect x="20" y="294" width="600" height="44" rx="10" fill="#18110E" opacity="0.82"/>
  <text x="36" y="321" font-family="sans-serif" font-size="15" fill="#FAF6EE">{subtitle}</text>
</svg>"""


def get_demo_recipe(base_url: str = "") -> RecipeOutput:
    prefix = base_url.rstrip("/")
    return RecipeOutput(
        title="Dadi's Slow-Simmered Gajar Ka Halwa",
        prep_summary=(
            "Traditional winter carrot pudding translated from casual Hinglish instructions "
            "into exact beginner-friendly measurements and pan-ready visual cues. "
            "Prep: 15 mins · Cook: 40 mins · Serves 4."
        ),
        ingredients=[
            IngredientItem(
                name="Red Winter Carrots (Laal Gajar), finely grated",
                spoken_estimate="ek kilo ke aas-paas laal gajar",
                calibrated_quantity="1 kg (approx. 6–7 medium carrots)",
                confidence="high",
            ),
            IngredientItem(
                name="Pure Desi Ghee",
                spoken_estimate="thoda sa ghee shuru mein, aur thoda upar se",
                calibrated_quantity="3 tbsp total (2 tbsp to roast + 1 tbsp finishing)",
                confidence="medium",
            ),
            IngredientItem(
                name="Full-Cream Milk",
                spoken_estimate="aadha litre ke kareeb doodh daal do",
                calibrated_quantity="500 ml (2 cups) whole milk",
                confidence="high",
            ),
            IngredientItem(
                name="Granulated Sugar (Cheeni)",
                spoken_estimate="meetha apne hisaab se, ek mutthi bhar se thoda zyada",
                calibrated_quantity="120 g (1/2 cup + 2 tbsp; taste before adding final tbsp)",
                confidence="medium",
            ),
            IngredientItem(
                name="Khoya / Mawa, crumbled",
                spoken_estimate="ek chhoti katori mawa",
                calibrated_quantity="150 g (approx. 3/4 cup loosely packed)",
                confidence="high",
            ),
            IngredientItem(
                name="Green Cardamom Powder (Elaichi)",
                spoken_estimate="chutki bhar elaichi koot ke",
                calibrated_quantity="1/2 tsp freshly ground cardamom",
                confidence="high",
            ),
            IngredientItem(
                name="Almonds & Cashews, slivered",
                spoken_estimate="thoda dry fruit kaat ke",
                calibrated_quantity="3 tbsp mixed (approx. 10 almonds, 10 cashews)",
                confidence="low",
            ),
        ],
        steps=[
            RecipeStep(
                step_number=1,
                start_time=4.0,
                end_time=18.0,
                original_hinglish_quote="Kadhai garam karke thoda sa ghee daal do, phir gajar ko 5-7 minute ache se bhuno.",
                clear_english_instruction=(
                    "Heat a heavy-bottomed kadhai over medium heat and melt 2 tbsp desi ghee. "
                    "Add 1 kg grated carrots and saute continuously for 6–7 minutes."
                ),
                visual_checkpoint_description=(
                    "Carrot shreds turn from matte bright red-orange to a glossy, deeper tangerine "
                    "and shrink by roughly one-third in volume."
                ),
                keyframe_url=f"{prefix}/api/demo/frames/1.svg",
                pro_tip="Do not skip roasting in ghee first—this seals carrot aroma and prevents a boiled taste.",
            ),
            RecipeStep(
                step_number=2,
                start_time=18.5,
                end_time=35.0,
                original_hinglish_quote="Ab isme aadha litre doodh daal ke dheemi aanch pe pakne chhod do.",
                clear_english_instruction=(
                    "Pour in 500 ml (2 cups) full-cream milk. Bring to a gentle simmer, then reduce "
                    "heat to medium-low and cook uncovered, stirring every 3–4 minutes."
                ),
                visual_checkpoint_description=(
                    "Milk reaches just below the top layer of carrots with small steady bubbles around the rim—never a violent boil."
                ),
                keyframe_url=f"{prefix}/api/demo/frames/2.svg",
                pro_tip="Scrape milk solids clinging to the sides of the kadhai back into the pan as it simmers.",
            ),
            RecipeStep(
                step_number=3,
                start_time=35.5,
                end_time=54.0,
                original_hinglish_quote="Jab tak doodh bilkul sookh na jaye aur gajar naram na ho, chalate raho.",
                clear_english_instruction=(
                    "Continue simmering for 18–22 minutes until almost all liquid evaporates and "
                    "the carrots crush effortlessly between your fingers."
                ),
                visual_checkpoint_description=(
                    "Only moist, creamy ribbons remain—dragging a spatula across the bottom leaves a clean path for 1–2 seconds."
                ),
                keyframe_url=f"{prefix}/api/demo/frames/3.svg",
                pro_tip="Never add sugar while milk is still pooling—sugar slows down carrot softening.",
            ),
            RecipeStep(
                step_number=4,
                start_time=54.5,
                end_time=70.0,
                original_hinglish_quote="Ab andaaz se cheeni daal do, dekho paani chhootega—usko phir se sukhana hai.",
                clear_english_instruction=(
                    "Stir in 120 g (1/2 cup + 2 tbsp) sugar. The mixture will turn loose and syrupy; "
                    "cook on medium heat for 6–8 minutes while stirring frequently."
                ),
                visual_checkpoint_description=(
                    "The halwa turns noticeably darker ruby-orange with a mirror-like syrup gloss that slowly thickens back up."
                ),
                keyframe_url=f"{prefix}/api/demo/frames/4.svg",
                pro_tip="Taste right after the sugar melts so you can adjust sweetness before the final dry-down.",
            ),
            RecipeStep(
                step_number=5,
                start_time=70.5,
                end_time=84.0,
                original_hinglish_quote="Gas kam karke mawa aur chutki bhar elaichi mila do.",
                clear_english_instruction=(
                    "Lower the flame to low, crumble in 150 g khoya (mawa) along with 1/2 tsp cardamom powder, "
                    "and fold gently for 3–4 minutes."
                ),
                visual_checkpoint_description=(
                    "Creamy white khoya speckles soften and streak evenly through the deep orange halwa without disappearing completely."
                ),
                keyframe_url=f"{prefix}/api/demo/frames/5.svg",
                pro_tip="Keep some mawa in pea-sized crumbles rather than over-mashing for classic halwai texture.",
            ),
            RecipeStep(
                step_number=6,
                start_time=84.5,
                end_time=96.0,
                original_hinglish_quote="Aakhir mein ek chamach ghee aur bhune dry fruit daal ke gas band kar do.",
                clear_english_instruction=(
                    "Stir in the final 1 tbsp desi ghee and 3 tbsp toasted slivered almonds & cashews. "
                    "Cook 1–2 minutes until fragrant, then switch off the heat."
                ),
                visual_checkpoint_description=(
                    "A thin sheen of ghee separates along the edges and the entire halwa mass pulls cleanly away from the pan."
                ),
                keyframe_url=f"{prefix}/api/demo/frames/6.svg",
                pro_tip="Serve warm; leftovers taste even richer the next day when gently warmed with a teaspoon of milk.",
            ),
        ],
    )
