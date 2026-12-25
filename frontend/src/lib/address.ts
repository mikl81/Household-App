/** Google and Plaid only send people back to the one address they were told about, so connecting starts there. */
export const isHere = (address: string) => {
  try {
    return new URL(address).origin === window.location.origin;
  } catch {
    return false;
  }
};
