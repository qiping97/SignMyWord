// How long someone signed on camera today. It stays in this browser and starts at zero each day.

const KEY = "signed-today";
const today = () => new Date().toDateString(); // the user's own day, not the server's

export function secondsToday(): number {
  try {
    const { day, seconds } = JSON.parse(localStorage.getItem(KEY) ?? "{}");
    return day === today() && seconds > 0 ? seconds : 0;
  } catch {
    return 0;
  }
}

export function addSeconds(seconds: number): void {
  localStorage.setItem(KEY, JSON.stringify({ day: today(), seconds: secondsToday() + seconds }));
}
