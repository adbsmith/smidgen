import '@testing-library/jest-dom/vitest';

import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

afterEach(cleanup);

// jsdom leaves these out
HTMLDialogElement.prototype.showModal ??= function showModal() { this.open = true; };
HTMLDialogElement.prototype.close ??= function close() { this.open = false; };
HTMLElement.prototype.showPopover ??= function showPopover() { this.removeAttribute('popover'); };
HTMLElement.prototype.hidePopover ??= () => {};
window.scrollTo = () => {};
