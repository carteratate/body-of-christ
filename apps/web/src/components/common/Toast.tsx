"use client";

import { useCallback, useEffect, useState } from "react";

interface ToastProps {
  message: string;
  type?: "success" | "error";
}

export function Toast({ message, type = "success" }: ToastProps) {
  const textColor = type === "error" ? "text-brand-danger" : "text-brand-accent";

  return (
    <div role="status" className="fixed bottom-6 right-6 z-50">
      <div className={`bg-brand-surface ${textColor} rounded-lg px-4 py-3 shadow-lg text-sm font-medium max-w-xs`}>
        {message}
      </div>
    </div>
  );
}

interface ToastState {
  message: string;
  type: "success" | "error";
  visible: boolean;
}

export function useToast(): {
  toast: ToastState;
  showToast: (message: string, type?: "success" | "error") => void;
} {
  const [toast, setToast] = useState<ToastState>({
    message: "",
    type: "success",
    visible: false,
  });

  const showToast = useCallback((message: string, type: "success" | "error" = "success") => {
    setToast({ message, type, visible: true });
  }, []);

  // Every showToast makes a new object, so each message gets its full three seconds.
  useEffect(() => {
    if (!toast.visible) return;
    const id = setTimeout(() => setToast((prev) => ({ ...prev, visible: false })), 3000);
    return () => clearTimeout(id);
  }, [toast]);

  return { toast, showToast };
}
