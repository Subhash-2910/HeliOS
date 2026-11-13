import { MotionConfig } from "framer-motion";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { DesktopShell } from "@/components/shell/DesktopShell";
import { Toaster } from "@/components/shell/Toaster";
import { type ReducedMotionSetting, useSettingsStore } from "@/lib/store";
import { Agent } from "@/screens/Agent";
import { Agents } from "@/screens/Agents";
import { AuditUndo } from "@/screens/AuditUndo";
import { Desktop } from "@/screens/Desktop";
import { Inspector } from "@/screens/Inspector";
import { Interceptor } from "@/screens/Interceptor";
import { Lab } from "@/screens/Lab";
import { LabFreeze } from "@/screens/LabFreeze";
import { Knowledge } from "@/screens/Knowledge";
import { Policy } from "@/screens/Policy";
import { Rules } from "@/screens/Rules";
import { Scoreboard } from "@/screens/Scoreboard";
import { Styleguide } from "@/screens/Styleguide";
import { Workflows } from "@/screens/Workflows";

const REDUCED_TO_MOTION_CONFIG: Record<ReducedMotionSetting, "user" | "always" | "never"> = {
  system: "user",
  on: "always",
  off: "never",
};

export function App() {
  const reducedMotion = useSettingsStore((s) => s.reducedMotion);

  return (
    // "always" turns transform animations into plain fades app-wide; "user" follows the OS.
    <MotionConfig reducedMotion={REDUCED_TO_MOTION_CONFIG[reducedMotion]}>
      <BrowserRouter>
        <Routes>
          {/* Outside the shell: a <Navigate> held in the screen transition's exit
              would fire again on every later location change and bounce back here. */}
          <Route index element={<Navigate to="/agent" replace />} />
          {/* Paths match components/shell/nav.ts. */}
          <Route element={<DesktopShell />}>
            <Route path="desktop" element={<Desktop />} />
            <Route path="knowledge" element={<Knowledge />} />
            <Route path="agent" element={<Agent />} />
            <Route path="agents" element={<Agents />} />
            <Route path="rules" element={<Rules />} />
            <Route path="interceptor" element={<Interceptor />} />
            <Route path="workflows" element={<Workflows />} />
            <Route path="scoreboard" element={<Scoreboard />} />
            <Route path="inspector" element={<Inspector />} />
            <Route path="policy" element={<Policy />} />
            <Route path="audit" element={<AuditUndo />} />
          </Route>
          <Route path="/styleguide" element={<Styleguide />} />
          <Route path="/lab" element={<Lab />} />
          <Route path="/lab/freeze" element={<LabFreeze />} />
          <Route path="*" element={<Navigate to="/agent" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster />
    </MotionConfig>
  );
}
