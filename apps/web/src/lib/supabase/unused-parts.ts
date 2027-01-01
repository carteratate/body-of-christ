// Stands in, in the browser, for the parts of supabase-js this site never uses there: it signs
// readers in with Supabase and asks its own API for everything else. next.config.ts puts this
// in their place; the real ones are a third of a signed-in page's own code. To use one in the
// browser, take its package out of that list.

/** Supabase's client tells it each new token. */
export class RealtimeClient {
  setAuth(): Promise<void> { return Promise.resolve(); }
}

class Unused {}
export { Unused as PostgrestClient, Unused as StorageClient, Unused as FunctionsClient };
export const FunctionRegion = {};
export {
  Unused as PostgrestError, Unused as StorageApiError, Unused as FunctionsError,
  Unused as FunctionsFetchError, Unused as FunctionsHttpError, Unused as FunctionsRelayError,
};
