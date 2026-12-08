export function triagePresentation(disposition: string | undefined) {
  const emergency = disposition === "EMERGENCY_ESCALATION";
  const outpatient = disposition === "OUTPATIENT_NAVIGATION_ALLOWED";
  const canRespond = disposition === "IN_PROGRESS" || disposition === "CLARIFICATION_REQUIRED";
  return { emergency, outpatient, canRespond, review: !emergency && !outpatient && !canRespond };
}
