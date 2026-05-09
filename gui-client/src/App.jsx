import React from "react";
import FloatingBallApp from "./features/recording/FloatingBallApp.jsx";

const SettingsPage = React.lazy(() =>
  import("./settings.jsx").then((module) => ({ default: module.SettingsPage }))
);

export default function App() {
  const searchParams = new URLSearchParams(window.location.search);
  const page = searchParams.get("page");
  const panel = searchParams.get("panel");

  if (page === "settings" || panel === "control") {
    return (
      <React.Suspense fallback={<div className="loading">加载设置页面...</div>}>
        <SettingsPage />
      </React.Suspense>
    );
  }

  return <FloatingBallApp />;
}
