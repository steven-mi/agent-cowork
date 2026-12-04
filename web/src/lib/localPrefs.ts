/** Browser-local preferences (this computer only — never synced). */

const NOTIFY_ON_COMPLETE_KEY = "uad.notifyOnChatComplete";

export function loadNotifyOnChatComplete(): boolean {
  try {
    return localStorage.getItem(NOTIFY_ON_COMPLETE_KEY) === "1";
  } catch {
    return false;
  }
}

export function saveNotifyOnChatComplete(enabled: boolean): void {
  try {
    if (enabled) {
      localStorage.setItem(NOTIFY_ON_COMPLETE_KEY, "1");
    } else {
      localStorage.removeItem(NOTIFY_ON_COMPLETE_KEY);
    }
  } catch {
    /* ignore quota / private mode */
  }
}
