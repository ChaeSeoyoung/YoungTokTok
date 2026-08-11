import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "영톡톡 | 오늘도 신나는 모험을 떠나요",
  description: "영톡이와 함께 아이의 관심사로 만드는 맞춤형 영어 말하기 모험",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="ko">
      <body>{children}</body>
    </html>
  );
}
