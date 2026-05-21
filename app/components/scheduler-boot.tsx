"use client";

import { useEffect } from "react";

export function SchedulerBoot() {
  useEffect(() => {
    fetch("/api/scheduler/start", { method: "POST" }).catch(() => undefined);
  }, []);

  return null;
}
