export const LONG_WAIT_MS = 15_000;
export const GIVE_UP_MS = 60_000;

export function waitStage(elapsedMs) {
  if (elapsedMs >= GIVE_UP_MS) return "gave_up";
  return elapsedMs >= LONG_WAIT_MS ? "long" : "normal";
}
