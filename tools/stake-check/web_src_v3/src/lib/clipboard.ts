export async function copyText(
  value: string,
  writeText: (text: string) => Promise<void> = (text) => navigator.clipboard.writeText(text),
): Promise<boolean> {
  try {
    await writeText(value)
    return true
  } catch {
    return false
  }
}

