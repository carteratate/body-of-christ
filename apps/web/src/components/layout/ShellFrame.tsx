"use client";

import type { ComponentType, ReactNode } from "react";
import { MobileTopBar } from "./MobileTopBar";
import { drawsOwnTop, PendingPageCover, useFramePathname } from "./PendingPage";
import type { useMobileNavigationDrawer } from "./useMobileNavigationDrawer";

/** The page frame both shells draw: sidebar, mobile menu backdrop, top bar and content.
 *  The sidebar is passed in because AppShell loads it without server rendering. */
export function ShellFrame({ Sidebar, menu, banner, children }: {
  Sidebar: ComponentType<{ isMobileOpen: boolean; onCloseMobile: () => void }>;
  menu: ReturnType<typeof useMobileNavigationDrawer>;
  banner?: ReactNode;
  children: ReactNode;
}) {
  const hasTopBar = !drawsOwnTop(useFramePathname());
  const topBar = <MobileTopBar isOpen={menu.open} onOpenMenu={() => menu.openMenu()} />;
  return (
    <div className="flex h-full bg-brand-bg text-brand-primary">
      <Sidebar isMobileOpen={menu.open} onCloseMobile={menu.close} />
      {menu.open && (
        <div
          className="max-md:fixed max-md:inset-0 max-md:z-30 max-md:bg-black/50"
          onClick={menu.close}
          aria-hidden="true"
        />
      )}
      <main inert={menu.open ? true : undefined} className="flex flex-1 min-h-0 min-w-0 flex-col overflow-hidden">
        {hasTopBar && topBar}
        {banner}
        {children}
        <PendingPageCover hasTopBar={hasTopBar} topBar={topBar} />
      </main>
    </div>
  );
}
