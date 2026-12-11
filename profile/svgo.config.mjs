export default { multipass: true, js2svg: { pretty: false }, plugins: [
  { name: 'preset-default', params: { overrides: { cleanupIds: false, convertPathData: { floatPrecision: 1 },
    inlineStyles: false, mergeStyles: false, collapseGroups: false, removeUnknownsAndDefaults: false,
    cleanupNumericValues: { floatPrecision: 1 } } } } ] };
