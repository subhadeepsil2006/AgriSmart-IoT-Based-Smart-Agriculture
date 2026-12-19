"""
Source of truth for crop / disease information shown in SmartAgri.

Run `python build_disease_info.py` to validate coverage against the 38-class mapping and
emit  ai-service/data/disease_info.json  and  frontend/src/data/diseaseInfo.json.

IMPORTANT: this is general agronomic guidance for decision support, NOT a laboratory
diagnosis. Product names / doses are deliberately omitted - they depend on country,
crop stage and local regulations; users are told to follow local extension advice and
product labels.
"""

DISCLAIMER = (
    "This result comes from an AI image classifier trained on lab-style leaf photos. "
    "It is decision support, not a laboratory diagnosis. Confirm with your local agricultural "
    "extension officer or a plant pathology lab before applying treatments."
)

HEALTHY_MESSAGE = "Your plant appears healthy based on the available image classification."

# Only crops that really exist in the 38-class PlantVillage mapping.
CROP_DISPLAY = {
    "Apple": "Apple",
    "Blueberry": "Blueberry",
    "Cherry_(including_sour)": "Cherry",
    "Corn_(maize)": "Corn (Maize)",
    "Grape": "Grape",
    "Orange": "Orange",
    "Peach": "Peach",
    "Pepper,_bell": "Bell Pepper",
    "Potato": "Potato",
    "Raspberry": "Raspberry",
    "Soybean": "Soybean",
    "Squash": "Squash",
    "Strawberry": "Strawberry",
    "Tomato": "Tomato",
}

# Honest per-crop limitations that follow from the training data itself.
CROP_LIMITATIONS = {
    "Blueberry": "The training data contains only healthy blueberry leaves, so this app cannot detect any blueberry disease. 'Healthy' only means the leaf did not resemble any disease class the model knows.",
    "Raspberry": "The training data contains only healthy raspberry leaves, so this app cannot detect any raspberry disease. 'Healthy' only means the leaf did not resemble any disease class the model knows.",
    "Soybean": "The training data contains only healthy soybean leaves, so this app cannot detect any soybean disease. 'Healthy' only means the leaf did not resemble any disease class the model knows.",
    "Orange": "The training data contains only one orange class (Huanglongbing / citrus greening) and NO healthy orange class. A healthy orange leaf may therefore be wrongly flagged, so treat this result as a prompt for expert inspection, not a diagnosis.",
    "Squash": "The training data contains only one squash class (powdery mildew) and NO healthy squash class. A healthy squash leaf may therefore be wrongly flagged, so check the leaf yourself before treating.",
}

# Short, crop-specific care tips used for HEALTHY results.
HEALTHY_CARE = {
    "Apple": "Keep the canopy open with annual pruning, rake fallen leaves in autumn and scout regularly for scab, rust and fire blight.",
    "Blueberry": "Maintain acidic soil (pH about 4.5-5.5), mulch to hold moisture and prune old canes to keep airflow good.",
    "Cherry_(including_sour)": "Prune for airflow, avoid overhead irrigation late in the day and remove mummified fruit and fallen leaves.",
    "Corn_(maize)": "Rotate crops, balance nitrogen and scout lower leaves weekly during humid weather for blights and rusts.",
    "Grape": "Keep shoots trained and leaves thinned around clusters so the canopy dries quickly; remove mummified berries in winter.",
    "Orange": "Control the Asian citrus psyllid vector, keep trees well fed and watered, and inspect leaves for blotchy mottling.",
    "Peach": "Prune to an open vase shape, thin fruit and avoid prolonged leaf wetness to limit bacterial spot.",
    "Pepper,_bell": "Use clean seed or transplants, avoid working among wet plants and rotate away from peppers and tomatoes.",
    "Potato": "Use certified seed tubers, hill soil around plants and scout weekly in cool, wet weather for blight.",
    "Raspberry": "Remove old fruited canes after harvest, thin new canes for airflow and keep weeds down.",
    "Soybean": "Rotate with non-legumes, avoid compacted wet fields and scout during flowering and pod fill.",
    "Squash": "Water at the base, give plants room for airflow and scout the undersides of leaves for early powdery mildew.",
    "Strawberry": "Renovate beds after harvest, use clean runners and drip irrigation to keep foliage dry.",
    "Tomato": "Stake and prune for airflow, mulch to stop soil splash, water at the base and rotate beds yearly.",
}

# Disease classes only (healthy classes are generated). Keys MUST equal class names.
DISEASES = {
    "Apple___Apple_scab": {
        "disease": "Apple scab",
        "symptoms": ["Olive-green to brown velvety spots on leaves that later turn dark and scabby", "Distorted, cracked or corky scabs on fruit", "Premature leaf drop in severe cases"],
        "causes": ["Fungus Venturia inaequalis overwintering in fallen leaves", "Spread by rain splash during cool, wet spring weather"],
        "prevention": ["Rake and destroy or compost fallen leaves in autumn", "Prune for an open canopy so leaves dry quickly", "Plant scab-resistant varieties where possible"],
        "treatment": ["Remove heavily infected leaves and fruit", "Apply a fungicide registered for apple scab from bud break, following local advice and the label", "Rotate fungicide groups to limit resistance"],
        "advice": "Protection is most effective before infection; start spray timing at green tip and follow local scab-warning forecasts.",
    },
    "Apple___Black_rot": {
        "disease": "Apple black rot",
        "symptoms": ["Purple-edged 'frog-eye' leaf spots with tan centres", "Brown, rotting fruit with concentric rings that shrivels into a black mummy", "Cankers on limbs and branches"],
        "causes": ["Fungus Botryosphaeria obtusa surviving in cankers and mummified fruit", "Warm, humid weather and wounded or stressed trees"],
        "prevention": ["Prune out dead wood and cankers", "Remove mummified fruit from trees and the ground", "Avoid wounding bark and keep trees well nourished"],
        "treatment": ["Cut out cankers well below the visible margin and destroy the material", "Use a registered fungicide programme during warm, wet periods as advised locally", "Dispose of infected fruit away from the orchard"],
        "advice": "Sanitation (removing the inoculum) gives the largest benefit; spraying alone will not clear established cankers.",
    },
    "Apple___Cedar_apple_rust": {
        "disease": "Cedar apple rust",
        "symptoms": ["Bright yellow-orange spots on the upper leaf surface", "Small tube-like projections on the underside of spots", "Spotted, deformed fruit and early leaf drop"],
        "causes": ["Fungus Gymnosporangium juniperi-virginianae needing both apple and juniper/red cedar hosts", "Spores released from cedar galls during wet spring weather"],
        "prevention": ["Remove nearby juniper or red cedar where practical", "Plant rust-resistant apple varieties", "Improve airflow in the canopy"],
        "treatment": ["Apply a registered fungicide from pink bud through petal fall as advised locally", "Remove severely infected leaves where manageable"],
        "advice": "The disease needs two hosts - managing cedars near the orchard is the most durable control.",
    },
    "Cherry_(including_sour)___Powdery_mildew": {
        "disease": "Cherry powdery mildew",
        "symptoms": ["White powdery fungal growth on young leaves and shoots", "Curled, puckered or stunted new leaves", "White patches on fruit in severe cases"],
        "causes": ["Fungus Podosphaera clandestina", "Warm days, cool nights and dense, shaded canopies"],
        "prevention": ["Prune for light and airflow", "Avoid excess nitrogen that drives soft new growth", "Choose resistant rootstocks/varieties where available"],
        "treatment": ["Remove infected shoots", "Use a fungicide registered for powdery mildew starting at first signs, following local advice", "Alternate fungicide groups"],
        "advice": "Young leaves are most susceptible; act early in the season and protect new growth after harvest.",
    },
    "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot": {
        "disease": "Gray leaf spot (Cercospora)",
        "symptoms": ["Narrow, rectangular tan to gray lesions running parallel to leaf veins", "Lesions merge and blight whole leaves in humid weather", "Lower leaves affected first"],
        "causes": ["Fungus Cercospora zeae-maydis surviving in corn residue", "Warm, humid weather and continuous corn / no-till residue"],
        "prevention": ["Rotate away from corn for at least one year", "Bury or manage infected residue", "Plant hybrids with good gray leaf spot tolerance and avoid very dense stands"],
        "treatment": ["Apply a registered foliar fungicide at tasselling if disease is moving up the plant, following local thresholds", "Prioritise protection of the ear leaf and the leaves above it"],
        "advice": "Scout lower leaves from mid-season; decisions should be based on how far lesions have moved up the plant.",
    },
    "Corn_(maize)___Common_rust_": {
        "disease": "Common rust",
        "symptoms": ["Small, circular to elongated cinnamon-brown powdery pustules on both leaf surfaces", "Pustules turn black late in the season", "Heavy infection can yellow and dry leaves"],
        "causes": ["Fungus Puccinia sorghi", "Cool, humid weather and wind-blown spores from warmer regions"],
        "prevention": ["Plant resistant hybrids", "Plant early so crops mature before heavy rust pressure", "Avoid very dense plantings"],
        "treatment": ["Fungicide is rarely needed on resistant hybrids; where susceptible hybrids are heavily infected before silking, use a registered fungicide as locally advised"],
        "advice": "Most field corn tolerates moderate rust; treat only if pustules are widespread on leaves above the ear before or around silking.",
    },
    "Corn_(maize)___Northern_Leaf_Blight": {
        "disease": "Northern leaf blight",
        "symptoms": ["Long (2.5-15 cm) gray-green to tan cigar-shaped lesions", "Lesions can darken with spores in humid weather", "Severe blight causes extensive leaf death"],
        "causes": ["Fungus Exserohilum turcicum overwintering in residue", "Moderate temperatures, heavy dews and frequent rain"],
        "prevention": ["Rotate crops and manage residue", "Plant resistant hybrids", "Avoid high plant density"],
        "treatment": ["Apply a registered foliar fungicide at or before tasselling if lesions are spreading on upper leaves, following local advice"],
        "advice": "Early infection before silking causes the largest yield loss; scout fields weekly in cool, wet spells.",
    },
    "Grape___Black_rot": {
        "disease": "Grape black rot",
        "symptoms": ["Small tan-brown leaf spots with dark borders and tiny black dots", "Berries shrivel into hard black mummies", "Lesions on shoots and tendrils"],
        "causes": ["Fungus Guignardia bidwellii overwintering in mummies and canes", "Warm, wet weather during bloom and early berry development"],
        "prevention": ["Remove mummified berries and infected canes", "Train and thin shoots for airflow and sun exposure", "Control weeds under vines"],
        "treatment": ["Apply a registered fungicide protectively from early shoot growth through fruit set, as advised locally", "Remove infected clusters promptly"],
        "advice": "Berries are most susceptible from bloom to about 4-5 weeks later - this is the critical protection window.",
    },
    "Grape___Esca_(Black_Measles)": {
        "disease": "Esca (black measles)",
        "symptoms": ["Interveinal 'tiger-stripe' yellowing and browning of leaves", "Dark spots on berries ('measles') and berry shrivel", "Sudden vine collapse (apoplexy) in hot weather"],
        "causes": ["Complex of wood-rotting fungi (e.g. Phaeomoniella, Phaeoacremonium, Fomitiporia)", "Large pruning wounds and vine stress"],
        "prevention": ["Prune in dry weather and protect large wounds", "Avoid unnecessary large cuts", "Use clean planting material"],
        "treatment": ["No fully curative treatment exists once established", "Remove and destroy dead or declining vines/wood", "Consider trunk renewal on partially affected vines under expert guidance"],
        "advice": "Esca is a chronic trunk disease; focus on prevention and sanitation, and seek local viticulture advice.",
    },
    "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)": {
        "disease": "Grape leaf blight (Isariopsis leaf spot)",
        "symptoms": ["Irregular dark brown to reddish spots on leaves", "Spots can merge, causing leaf scorching and early defoliation", "Fine dark fungal growth on the underside of spots"],
        "causes": ["Fungus Pseudocercospora vitis (Isariopsis clavispora)", "Warm, humid conditions late in the season"],
        "prevention": ["Remove fallen infected leaves", "Maintain an open canopy and good airflow", "Avoid excess nitrogen"],
        "treatment": ["Apply a registered fungicide if the disease is spreading, following local recommendations", "Remove badly affected leaves where practical"],
        "advice": "Usually a late-season problem; early canopy management reduces how fast it develops.",
    },
    "Orange___Haunglongbing_(Citrus_greening)": {
        "disease": "Huanglongbing (citrus greening)",
        "symptoms": ["Asymmetric blotchy yellow mottling of leaves (unlike symmetrical nutrient deficiency)", "Small, lopsided, bitter fruit that stays green at the bottom", "Twig dieback and thinning canopy"],
        "causes": ["Bacterium Candidatus Liberibacter spp.", "Spread by the Asian citrus psyllid and by infected budwood"],
        "prevention": ["Plant certified disease-free nursery trees", "Monitor and control the Asian citrus psyllid", "Do not move citrus plant material from affected areas"],
        "treatment": ["There is no cure; infected trees should be confirmed by lab testing (PCR) and removed under local plant-protection rules", "Nutrition and psyllid control can slow decline but not remove the infection"],
        "advice": "Report suspected cases to your local agriculture or plant-protection authority - early removal protects neighbouring trees.",
    },
    "Peach___Bacterial_spot": {
        "disease": "Peach bacterial spot",
        "symptoms": ["Small angular, water-soaked leaf spots that turn purple-brown and drop out ('shot-hole')", "Premature yellowing and leaf drop", "Sunken dark pitted spots on fruit"],
        "causes": ["Bacterium Xanthomonas arboricola pv. pruni", "Wind-driven rain, warm wet weather and susceptible varieties"],
        "prevention": ["Plant tolerant varieties", "Avoid excess nitrogen and overhead irrigation", "Keep trees pruned open"],
        "treatment": ["Copper- or antibiotic-based bactericide programmes may reduce spread where registered; follow local recommendations and labels", "Remove severely infected shoots"],
        "advice": "Control is preventive; no product eliminates bacterial spot once it is established.",
    },
    "Pepper,_bell___Bacterial_spot": {
        "disease": "Bell pepper bacterial spot",
        "symptoms": ["Small, water-soaked leaf spots that become brown with yellow halos", "Raised, scabby spots on fruit", "Leaf yellowing and drop exposing fruit to sunscald"],
        "causes": ["Bacteria Xanthomonas spp. carried on seed, transplants and debris", "Warm, wet, windy weather"],
        "prevention": ["Use disease-free seed and transplants", "Rotate away from peppers and tomatoes for 2-3 years", "Do not handle wet plants and avoid overhead irrigation"],
        "treatment": ["Copper-based sprays may slow spread where registered; follow local advice and the label", "Remove and destroy infected plants and residue after harvest"],
        "advice": "Start with clean seed and transplants - this is the most effective control.",
    },
    "Potato___Early_blight": {
        "disease": "Potato early blight",
        "symptoms": ["Dark brown leaf spots with concentric 'target' rings", "Yellowing around lesions, starting on older leaves", "Dark sunken lesions on tubers in severe cases"],
        "causes": ["Fungus Alternaria solani", "Warm weather with alternating wet and dry periods and stressed, nutrient-poor plants"],
        "prevention": ["Rotate with non-solanaceous crops for 2+ years", "Keep plants well fertilised and irrigated", "Remove volunteer potatoes and crop debris"],
        "treatment": ["Apply a registered protectant fungicide at first symptoms as locally advised", "Remove heavily infected lower leaves where practical"],
        "advice": "Healthy, unstressed plants resist early blight much better; avoid late-season nitrogen or water stress.",
    },
    "Potato___Late_blight": {
        "disease": "Potato late blight",
        "symptoms": ["Large, water-soaked, dark green-brown blotches on leaves", "White fuzzy growth on leaf undersides in humid weather", "Brown rot of stems and firm brown rot in tubers"],
        "causes": ["Oomycete Phytophthora infestans", "Cool (10-20 \u00b0C), humid or wet weather; infected seed tubers and volunteers"],
        "prevention": ["Plant certified disease-free seed", "Destroy cull piles and volunteers", "Hill soil well to protect tubers and avoid overhead irrigation late in the day"],
        "treatment": ["Act immediately: apply a registered late-blight fungicide as per local advice, with systemic/protectant rotation", "Destroy or remove infected haulms before harvest and delay lifting tubers so spores wash off"],
        "advice": "Late blight can destroy a field within days in cool, wet weather - report to local advisers and treat urgently.",
    },
    "Squash___Powdery_mildew": {
        "disease": "Squash powdery mildew",
        "symptoms": ["White powdery patches on upper and lower leaf surfaces", "Leaves yellow, dry and die early", "Reduced yield and fruit quality"],
        "causes": ["Fungi such as Podosphaera xanthii", "Warm, dry days, humid nights and crowded, shaded plants"],
        "prevention": ["Plant resistant varieties", "Space plants for airflow and sun", "Avoid excess nitrogen"],
        "treatment": ["Remove badly affected leaves", "Apply a registered fungicide or an approved protectant (e.g. sulfur or potassium bicarbonate based) as locally advised, covering leaf undersides", "Rotate fungicide groups"],
        "advice": "Start protection at first signs - once leaves are coated, recovery is slow.",
    },
    "Strawberry___Leaf_scorch": {
        "disease": "Strawberry leaf scorch",
        "symptoms": ["Many small, dark purple spots on leaves that enlarge and merge", "Leaf tissue between spots turns reddish-brown, giving a scorched look", "Weakened plants with reduced yield"],
        "causes": ["Fungus Diplocarpon earlianum", "Warm, wet weather, overhead irrigation and infected plant residue"],
        "prevention": ["Plant resistant varieties and clean certified stock", "Renovate beds after harvest and remove old leaves", "Use drip irrigation and wide spacing"],
        "treatment": ["Remove and destroy infected leaves", "Apply a registered fungicide if the disease is spreading, following local advice and the label"],
        "advice": "Good renovation and airflow after harvest greatly reduce inoculum for the next season.",
    },
    "Tomato___Bacterial_spot": {
        "disease": "Tomato bacterial spot",
        "symptoms": ["Small, dark, water-soaked leaf spots with yellow halos", "Raised, scabby brown spots on fruit", "Leaves yellow and drop in severe cases"],
        "causes": ["Bacteria Xanthomonas spp. carried on seed, transplants and debris", "Warm, wet, windy conditions"],
        "prevention": ["Use pathogen-free seed and transplants", "Rotate with non-host crops for 2-3 years", "Avoid overhead irrigation and handling wet plants"],
        "treatment": ["Copper-based products may slow spread where registered; follow local advice and the label", "Remove severely infected plants and destroy crop residue"],
        "advice": "Prevention (clean seed, dry foliage) is far more effective than treatment.",
    },
    "Tomato___Early_blight": {
        "disease": "Tomato early blight",
        "symptoms": ["Brown leaf spots with concentric target rings, starting on the oldest leaves", "Yellowing around spots and leaf drop", "Dark, sunken, leathery spots near the fruit stem"],
        "causes": ["Fungus Alternaria solani", "Warm, humid weather and stressed or heavily fruiting plants"],
        "prevention": ["Rotate crops for 2+ years", "Mulch and stake plants to prevent soil splash", "Water at the base and keep plants well nourished"],
        "treatment": ["Remove lower infected leaves", "Apply a registered fungicide at first symptoms as locally advised and rotate fungicide groups"],
        "advice": "Keep foliage dry and plants unstressed; start action when the first lower-leaf spots appear.",
    },
    "Tomato___Late_blight": {
        "disease": "Tomato late blight",
        "symptoms": ["Large greasy, gray-green to brown blotches on leaves and stems", "White mould on leaf undersides in humid weather", "Firm, brown, greasy-looking rot on fruit"],
        "causes": ["Oomycete Phytophthora infestans", "Cool, wet, humid weather; infected transplants and nearby potatoes"],
        "prevention": ["Buy healthy transplants and destroy volunteer tomatoes/potatoes", "Space and stake plants for airflow", "Water early in the day at the base"],
        "treatment": ["Remove and destroy infected plants promptly (do not compost)", "Apply a registered late-blight fungicide protectively on remaining healthy plants as locally advised"],
        "advice": "Spreads very quickly in cool, wet weather - act the same day you notice it.",
    },
    "Tomato___Leaf_Mold": {
        "disease": "Tomato leaf mold",
        "symptoms": ["Pale green to yellow spots on the upper leaf surface", "Olive-green to brown velvety mould on the underside of spots", "Leaves curl, wither and drop"],
        "causes": ["Fungus Passalora fulva (Cladosporium fulvum)", "High humidity (above 85%) and poor ventilation, common in greenhouses"],
        "prevention": ["Increase ventilation and lower humidity", "Avoid wetting leaves and space plants well", "Choose resistant varieties"],
        "treatment": ["Remove infected leaves", "Apply a registered fungicide if needed, following local advice", "Disinfect greenhouse structures between crops"],
        "advice": "Humidity control is the key lever - ventilate and avoid overhead watering.",
    },
    "Tomato___Septoria_leaf_spot": {
        "disease": "Tomato Septoria leaf spot",
        "symptoms": ["Many small circular spots with dark borders and gray-white centres", "Tiny black specks (fruiting bodies) in the spot centres", "Lower leaves yellow and drop, exposing fruit"],
        "causes": ["Fungus Septoria lycopersici surviving on debris and weeds", "Warm, wet, humid weather and rain splash"],
        "prevention": ["Rotate crops and remove debris", "Mulch to prevent soil splash and stake plants", "Water at the base"],
        "treatment": ["Remove infected lower leaves", "Apply a registered protectant fungicide at first symptoms as locally advised"],
        "advice": "Start control early, from the first lower-leaf spots; the disease moves upward with splashing water.",
    },
    "Tomato___Spider_mites Two-spotted_spider_mite": {
        "disease": "Two-spotted spider mite damage",
        "symptoms": ["Fine yellow stippling on the upper leaf surface", "Fine webbing and tiny moving specks on leaf undersides", "Leaves bronze, dry and drop under heavy infestation"],
        "causes": ["Two-spotted spider mite (Tetranychus urticae), a pest rather than a pathogen", "Hot, dry, dusty conditions and plant water stress"],
        "prevention": ["Keep plants well watered and reduce dust", "Check leaf undersides regularly", "Conserve natural predators (avoid broad-spectrum insecticides)"],
        "treatment": ["Spray leaf undersides with a strong jet of water or insecticidal soap", "Use a miticide registered for tomato if infestation is high, rotating modes of action per local advice", "Release predatory mites where available"],
        "advice": "Mites build up fast in hot, dry spells - confirm with a hand lens before treating.",
    },
    "Tomato___Target_Spot": {
        "disease": "Tomato target spot",
        "symptoms": ["Brown spots with concentric rings and yellow halos on leaves", "Sunken lesions on stems and fruit", "Leaf drop in severe infections"],
        "causes": ["Fungus Corynespora cassiicola", "Warm, humid weather and dense, poorly ventilated canopies"],
        "prevention": ["Rotate crops and remove debris", "Stake and prune for airflow", "Avoid overhead irrigation"],
        "treatment": ["Remove infected leaves", "Apply a registered fungicide at first symptoms as locally advised and rotate fungicide groups"],
        "advice": "Looks similar to early blight - if unsure, have a sample checked before choosing a fungicide.",
    },
    "Tomato___Tomato_Yellow_Leaf_Curl_Virus": {
        "disease": "Tomato yellow leaf curl virus",
        "symptoms": ["Upward curling and yellowing of young leaves", "Stunted plants with small leaves", "Flowers drop and fruit set is poor"],
        "causes": ["Begomovirus transmitted by the whitefly Bemisia tabaci", "Infected transplants and nearby infected weeds or crops"],
        "prevention": ["Use virus-free or resistant transplants", "Use fine insect-proof nets and yellow sticky traps", "Control whiteflies and remove weeds"],
        "treatment": ["No cure: remove and destroy infected plants early", "Manage whiteflies with integrated control as locally advised"],
        "advice": "Pull infected plants promptly - they are a virus source for the whole field.",
    },
    "Tomato___Tomato_mosaic_virus": {
        "disease": "Tomato mosaic virus",
        "symptoms": ["Mottled light and dark green mosaic pattern on leaves", "Leaf distortion (fern-like or curled leaves) and stunting", "Uneven fruit ripening and reduced yield"],
        "causes": ["Tobamovirus spread by contaminated hands, tools, seed and plant debris", "Very stable virus that survives on surfaces and in soil residue"],
        "prevention": ["Use certified virus-free or resistant seed", "Wash hands and disinfect tools; do not handle tobacco before tomatoes", "Remove crop residues and rotate"],
        "treatment": ["No cure: remove and destroy infected plants", "Disinfect tools, stakes and greenhouse surfaces"],
        "advice": "Hygiene is the control - treat infected plants as a contamination source.",
    },
}
