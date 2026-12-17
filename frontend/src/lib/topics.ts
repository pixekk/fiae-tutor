const ABBREVIATIONS = ['sql', 'oop', 'uml']

export function topicLabel(name: string): string {
  return ABBREVIATIONS.includes(name)
    ? name.toUpperCase()
    : name.charAt(0).toUpperCase() + name.slice(1)
}
