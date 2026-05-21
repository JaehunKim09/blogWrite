import type { Metadata } from "next";
import "./globals.css";
import { SchedulerBoot } from "./components/scheduler-boot";

export const metadata: Metadata = {
  title: "Auto Blog Writer",
  description: "Generate editable blog drafts from a topic."
};

export default function RootLayout({
  children
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="ko">
      <body>
        <SchedulerBoot />
        {children}
      </body>
    </html>
  );
}
