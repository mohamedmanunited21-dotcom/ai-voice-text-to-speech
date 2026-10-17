import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Arabic AI Voice Studio | استوديو الصوت العربي",
  description: "إنشاء تعليق صوتي عربي وتشكيل النص مع موسيقى ومؤثرات صوتية",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="ar" dir="rtl"><body>{children}</body></html>;
}
