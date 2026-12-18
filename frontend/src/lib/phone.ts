/** A link that fills in the Health Connect Webhook app's settings */
export function connectLink(address: string, token: string): string {
  const params = new URLSearchParams({
    v: '1',
    name: 'Smidgen',
    url: address,
    secret: token,
    types: 'STEPS,ACTIVE_CALORIES,WEIGHT,EXERCISE',
  });
  return `hcwebhook://add?${params}`;
}

/** Whether an address only leads to the computer it's opened on */
export const isOnlyThisComputer = (hostname: string) =>
  hostname === 'localhost' || hostname.endsWith('.localhost') || hostname.startsWith('127.') || hostname === '[::1]';
