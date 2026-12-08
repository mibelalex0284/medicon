let draft = "";

export function setTriageDraft(value: string) {
  draft = value;
}

export function takeTriageDraft() {
  const value = draft;
  draft = "";
  return value;
}
