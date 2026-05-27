// processCSVData.js


export const processCSVData = (data, fieldsToProcess) => {
  return data.map((original) => {

    const item = {}
    for (let rawKey in original) {

      const cleanKey = rawKey.replace(/^\uFEFF/, '').trim();
      item[cleanKey] = original[rawKey]
    }

    if (fieldsToProcess && Array.isArray(fieldsToProcess)) {
      fieldsToProcess.forEach((field) => {
        const val = item[field]
        if (typeof val === 'string' && val.includes(',')) {
          item[field] = parseCSVField(val)
        }
      })
    }

    return item
  }).filter(item => {

    return Object.values(item).some(value => 
      value !== null && value !== undefined && value !== ''
    );
  });
}


const parseCSVField = (field) => {
  const result = []
  let current = ''
  let insideQuotes = false

  for (let i = 0; i < field.length; i++) {
    const char = field[i]

    if (char === '"') {

      if (insideQuotes && field[i + 1] === '"') {
        current += '"'
        i++ // Skip the next quote because it belongs to an escaped pair
      } else {

        insideQuotes = !insideQuotes
      }
    } else if (char === ',' && !insideQuotes) {

      result.push(current)
      current = ''
    } else {
      current += char
    }
  }

  result.push(current)

  return result.map((str) => str.replace(/^"(.*)"$/, '$1').trim())
}