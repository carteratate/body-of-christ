"use client";

import { GOLD_LIFT } from "@/lib/lift";
import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { BarChart3, Bookmark, Church, History, Library, MessageSquareText, Search, Settings } from "lucide-react";
import { trackNavigationSelected } from "@/lib/analytics";
import { clearFeedbackContext } from "@/lib/feedbackContext";
import { useAppContext } from "./AppContext";
import { useFramePathname } from "./PendingPage";
import { useGuestGate } from "./guestGate";
import { GUEST_LIBRARY_PATH } from "@/lib/guest-library";
import { guestSearchHref } from "@/lib/readerNavigation";
import { GUEST_SEARCH_LIMIT } from "@/lib/trial";
import { NavPendingBar, usePendingNavigation } from "@/components/common/NavPending";
import { useIntentPrefetch } from "@/lib/useIntentPrefetch";
import { usePreviewParam } from "@/lib/usePreviewParam";

interface SidebarProps {
  isMobileOpen: boolean;
  onCloseMobile: () => void;
}

interface NavLinkProps {
  href: string;
  label: string;
  icon: React.ReactNode;
  active: boolean;
  onClick: (event: React.MouseEvent<HTMLAnchorElement>) => void;
  /** false for a link that never navigates (a guest-locked feature). */
  prefetch?: boolean;
  /** Told when the pointer or the keyboard reaches the link. */
  onIntent?: () => void;
}

function NavLink({ href, label, icon, active, onClick, prefetch, onIntent }: NavLinkProps) {
  return (
    <Link
      href={href}
      onClick={onClick}
      onPointerEnter={onIntent}
      onFocus={onIntent}
      prefetch={prefetch}
      className={`flex min-h-10 items-center gap-2 rounded-md px-3 py-2 text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent ${
        active
          ? "bg-brand-bg text-brand-accent"
          : "text-brand-muted hover:bg-brand-bg hover:text-brand-primary"
      }`}
    >
      {icon}
      <span>{label}</span>
    </Link>
  );
}

export function Sidebar({ isMobileOpen, onCloseMobile }: SidebarProps) {
  const router = useRouter();
  const pathname = useFramePathname();
  const preview = usePreviewParam();
  const { newSearch, warmSources } = useAppContext();
  const guestGate = useGuestGate();
  const [mobileViewport, setMobileViewport] = useState(false);
  const newSearchNavigation = usePendingNavigation();
  const searchHref = guestGate
    ? guestSearchHref(preview)
    : "/search";
  const guestAtLimit = Boolean(guestGate && guestGate.searchCount >= GUEST_SEARCH_LIMIT);
  // New Search is a button (it runs the guest limit gate and resets search state),
  // so nothing prefetches /search for it. Warm it once here, since it's one URL
  // reached from every page, and again on intent once that prefetch has gone stale.
  const newSearchIntent = useIntentPrefetch(searchHref, { enabled: !guestAtLimit });
  useEffect(() => {
    if (!guestAtLimit) router.prefetch(searchHref);
  }, [guestAtLimit, router, searchHref]);

  useEffect(() => {
    const media = window.matchMedia("(max-width: 767px)");
    const update = () => setMobileViewport(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  // On a phone nothing hovers: opening the menu is the sign that the Library may be next.
  useEffect(() => {
    if (isMobileOpen) warmSources?.();
  }, [isMobileOpen, warmSources]);

  function handleNewSearch() {
    if (guestGate && guestAtLimit) {
      guestGate.requestSignup("limit");
      return;
    }
    newSearchNavigation.push(searchHref);
    newSearch();
    onCloseMobile();
  }

  function handleOpenPastSearch(key: string) {
    if (!guestGate) return;
    guestGate.openPastSearch(key);
    if (pathname !== "/search/guest") newSearchNavigation.push(searchHref);
    onCloseMobile();
  }

  function handleNavClick(event: React.MouseEvent<HTMLAnchorElement>) {
    if (guestGate) {
      const destination = new URL(event.currentTarget.href).pathname;
      // Guest Library, About and Feedback are real links (their hrefs already point
      // at the guest pages, so the prefetch matches); every other link is locked.
      if (destination === GUEST_LIBRARY_PATH || destination === "/guest/about" || destination === "/guest/feedback") {
        onCloseMobile();
        return;
      }
      event.preventDefault();
      guestGate.requestSignup(
        destination === "/bookmarks"
          ? "saved"
          : destination === "/history"
            ? "history"
            : "feature",
      );
      return;
    }
    const destination = new URL(event.currentTarget.href).pathname;
    if (destination === "/feedback") clearFeedbackContext();
    trackNavigationSelected({
      destination,
      surface: mobileViewport ? "mobile_drawer" : "desktop_sidebar",
    });
    onCloseMobile();
  }

  const primary = [
    { href: guestGate ? GUEST_LIBRARY_PATH : "/sources", label: "Library", icon: <Library size={17} /> },
    { href: "/bookmarks", label: "Saved Passages", icon: <Bookmark size={17} /> },
    { href: "/history", label: "Search History", icon: <History size={17} /> },
  ];

  return (
    <>
      <aside
        id="mobile-nav-drawer"
        role={mobileViewport ? (isMobileOpen ? "dialog" : undefined) : "complementary"}
        aria-modal={mobileViewport && isMobileOpen ? true : undefined}
        aria-hidden={mobileViewport && !isMobileOpen ? true : undefined}
        inert={mobileViewport && !isMobileOpen ? true : undefined}
        aria-label={mobileViewport ? "TheoCorpus navigation" : "Primary navigation"}
        className={`flex h-full w-56 shrink-0 flex-col border-r border-brand-bg bg-brand-surface max-md:fixed max-md:inset-y-0 max-md:left-0 max-md:z-40 max-md:w-72 max-md:transition-transform max-md:duration-200 ${
          isMobileOpen ? "max-md:translate-x-0" : "max-md:-translate-x-full"
        }`}
      >
        <div className="flex justify-center border-b border-brand-bg px-4 py-4">
          <span className="whitespace-nowrap font-brand text-[1.75rem] leading-tight font-semibold text-brand-accent">TheoCorpus</span>
        </div>

        <div className="px-3 pt-3">
          <button
            type="button"
            onClick={handleNewSearch}
            {...newSearchIntent}
            aria-busy={newSearchNavigation.pending || undefined}
            className={`relative flex min-h-11 w-full items-center justify-center gap-2 rounded-md bg-brand-accent px-3 py-2 font-brand text-lg font-semibold text-brand-bg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-primary ${GOLD_LIFT}`}
          >
            <Search size={18} aria-hidden="true" />
            <span className="brand-caps-trim">New Search</span>
            <NavPendingBar pending={newSearchNavigation.pending} />
          </button>
        </div>

        <nav className="flex-1 overflow-y-auto px-3 py-4" aria-label="TheoCorpus">
          <p className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-widest text-brand-muted">Explore</p>
          <div className="space-y-1">
            {primary.map((item) => (
              <div key={item.href}>
                <NavLink
                  {...item}
                  active={
                    pathname === item.href
                    || (item.label === "Library" && (pathname.startsWith("/reader/") || pathname.startsWith("/library/")))
                  }
                  onClick={handleNavClick}
                  onIntent={item.label === "Library" ? warmSources : undefined}
                  prefetch={guestGate && item.href !== GUEST_LIBRARY_PATH ? false : undefined}
                />
                {/* A guest's earlier trial searches sit under Search History: reopening
                    one spends nothing. */}
                {item.href === "/history" && guestGate && guestGate.pastSearches.length > 0 && (
                  <ul className="mt-1 space-y-1 pl-6" aria-label="Your trial searches">
                    {[...guestGate.pastSearches].reverse().map((search) => (
                      <li key={search.key}>
                        <button
                          type="button"
                          onClick={() => handleOpenPastSearch(search.key)}
                          title={search.query}
                          className="flex min-h-10 w-full items-center rounded-md px-3 py-2 text-left text-sm text-brand-muted transition-colors hover:bg-brand-bg hover:text-brand-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-accent"
                        >
                          <span className="truncate">{search.query}</span>
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>

          <div className="mt-5 border-t border-brand-bg pt-4">
            <p className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-widest text-brand-muted">Tools</p>
            <NavLink href="/discover" label="Source Guide" icon={<BarChart3 size={17} />} active={pathname === "/discover"} onClick={handleNavClick} prefetch={guestGate ? false : undefined} />
          </div>

          <div className="mt-5 border-t border-brand-bg pt-4">
            <p className="mb-2 px-2 text-[10px] font-semibold uppercase tracking-widest text-brand-muted">Information</p>
            <div className="space-y-1">
              <NavLink href={guestGate ? "/guest/about" : "/about"} label="About" icon={<Church size={17} />} active={pathname === "/about" || pathname === "/guest/about"} onClick={handleNavClick} />
              <NavLink href={guestGate ? "/guest/feedback" : "/feedback"} label="Feedback" icon={<MessageSquareText size={17} />} active={pathname === "/feedback" || pathname === "/guest/feedback"} onClick={handleNavClick} />
              <NavLink href="/settings" label="Settings" icon={<Settings size={17} />} active={pathname === "/settings"} onClick={handleNavClick} prefetch={guestGate ? false : undefined} />
            </div>
          </div>
        </nav>
      </aside>
    </>
  );
}
