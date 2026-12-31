/** The public Library's page for a visitor without an account (pre-outreach sprint,
 *  workstream 2). /sources is the signed-in Library; the middleware sends each
 *  visitor to theirs. */
export const GUEST_LIBRARY_PATH = "/guest/sources";

/** Asks for the guest Library's list beside the code that draws it: `getPublicLibrary` takes
 *  this request over. Not a preload hint, which Safari downloads and then does not use. */
export const EARLY_LIBRARY_SCRIPT = `window.__guestLibrary=fetch("/v1/library").catch(function(){})`;
