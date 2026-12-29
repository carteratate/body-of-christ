// With both `app/` and `pages/`, Next types these hooks as nullable, for components a
// `pages/` route shares. Ours (`pages/library`) uses none of them, so they keep the `app/`
// types. Declared here because the last declaration of an overload wins.
import type { ReadonlyURLSearchParams } from "next/navigation";

declare module "next/navigation" {
  export function usePathname(): string;
  export function useSearchParams(): ReadonlyURLSearchParams;
}
