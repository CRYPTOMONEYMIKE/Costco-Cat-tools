export async function resolve(specifier, context, nextResolve) {
  try {
    return await nextResolve(specifier, context);
  } catch (error) {
    const relative = specifier.startsWith("./") || specifier.startsWith("../");
    const bare = relative && !specifier.endsWith(".ts") && !specifier.endsWith(".js") && !specifier.endsWith(".mjs");
    if (bare) {
      return nextResolve(`${specifier}.ts`, context);
    }
    throw error;
  }
}
