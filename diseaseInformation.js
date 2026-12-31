import hi from './i18n/diseases.hi.js'
import mr from './i18n/diseases.mr.js'

const diseaseInformation = new Map([
  ['bacterial_blight', {
    displayName: 'Bacterial Blight',
    description: 'A bacterial disease that can damage cotton leaves, stems, and bolls.',
    symptoms: 'Look for angular, water-soaked spots between leaf veins that darken over time. Stems or bolls may also develop dark patches.',
    causes: 'The bacteria can come from infected seed or crop residue. Splashing water and contaminated equipment can spread them.',
    prevention: 'Use certified seed, ask about locally recommended resistant varieties, and clean equipment before moving between fields.',
    actions: 'Photograph affected leaves and bolls, check nearby plants for similar spots, and avoid working through affected rows while the leaves are wet.',
  }],
  ['curl_virus', {
    displayName: 'Leaf Curl Virus',
    description: 'A viral disease that can distort cotton leaves and slow plant growth.',
    symptoms: 'Look for curled leaves, thickened veins, small leaf-like growths under leaves, or plants that stay shorter than nearby plants.',
    causes: 'Whiteflies can carry the virus from infected cotton or other host plants.',
    prevention: 'Check the undersides of leaves regularly for whiteflies and ask about cotton varieties suited to local disease pressure.',
    actions: 'Check nearby plants for curling and whiteflies. Take photos of both sides of affected leaves and note where symptoms appear in the field.',
  }],
  ['fussarium_wilt', {
    displayName: 'Fusarium Wilt',
    description: 'A fungal disease that interferes with the plant’s ability to move water from the roots.',
    symptoms: 'Look for yellowing, wilting, or stunted plants. The tissue inside the lower stem may turn brown.',
    causes: 'The fungus can persist in soil and spread through infested soil carried on boots or equipment. Infected seed can also spread it.',
    prevention: 'Clean soil from boots and equipment before moving between fields and ask about locally recommended resistant varieties.',
    actions: 'Mark patches of wilted plants and avoid moving soil from those areas. Ask an extension expert how to collect a sample for testing.',
  }],
  ['healthy', {
    displayName: 'Healthy',
    description: 'The model selected Healthy, so no disease was identified among its four supported classes. This does not guarantee the plant is healthy.',
    symptoms: 'Check the whole plant and nearby plants for spots, curling, yellowing, or wilting that may be outside the photo.',
    causes: 'If symptoms are present, pests, water stress, nutrient problems, or diseases outside the model’s classes could be involved.',
    prevention: 'Scout the field regularly and keep dated photos or notes so you can spot changes early.',
    actions: 'Continue monitoring. If symptoms persist, worsen, or spread, share photos and field observations with a local agricultural extension expert.',
  }],
])

export const diseaseClasses = [...diseaseInformation.keys()]

const localizedInformation = { hi, mr }

export function getDiseaseInformation(diseaseClass, language) {
  const english = diseaseInformation.get(diseaseClass)
  return english && (localizedInformation[language]?.[diseaseClass] ?? english)
}
