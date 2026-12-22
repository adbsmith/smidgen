/** Sending the browser to another site. An object, so the tests can stand in for it. */
export const browser = {
  go: (address: string) => window.location.assign(address),
};
