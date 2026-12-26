"use client";
import { Camera } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "./ui/button";

type Detector = { detect: (v: HTMLVideoElement) => Promise<{ rawValue: string }[]> };
declare global {
  interface Window {
    BarcodeDetector?: new (o: { formats: string[] }) => Detector;
  }
}

export const scannerAvailable = () => typeof window !== "undefined" && !!window.BarcodeDetector && !!navigator.mediaDevices?.getUserMedia;

/** Camera QR reader (BarcodeDetector). Calls onResult once with the QR text, then stops the camera. */
export function QrScanner({ onResult, onClose }: { onResult: (text: string) => void; onClose: () => void }) {
  const video = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let stream: MediaStream | undefined;
    let timer: ReturnType<typeof setInterval> | undefined;
    let stopped = false;
    (async () => {
      try {
        const detector = new window.BarcodeDetector!({ formats: ["qr_code"] });
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        if (stopped) return stream.getTracks().forEach((t) => t.stop());
        video.current!.srcObject = stream;
        await video.current!.play();
        timer = setInterval(async () => {
          const found = await detector.detect(video.current!).catch(() => []);
          if (found.length && !stopped) {
            stopped = true;
            onResult(found[0].rawValue);
          }
        }, 300);
      } catch {
        setError("Não foi possível abrir a câmera. Cole a chave de acesso no campo.");
      }
    })();
    return () => {
      stopped = true;
      clearInterval(timer);
      stream?.getTracks().forEach((t) => t.stop());
    };
  }, [onResult]);
  return (
    <div className="mb-3 overflow-hidden rounded-xl border bg-card">
      {error ? (
        <p role="alert" className="p-4 text-sm text-destructive">
          {error}
        </p>
      ) : (
        <video ref={video} muted playsInline aria-label="Câmera para ler o QR da nota" className="aspect-square w-full object-cover" />
      )}
      <div className="flex items-center justify-between gap-2 p-2">
        <span className="flex items-center gap-2 text-sm text-muted-foreground">
          <Camera aria-hidden className="size-4" />
          Aponte para o QR da nota
        </span>
        <Button variant="outline" size="sm" onClick={onClose}>
          Fechar
        </Button>
      </div>
    </div>
  );
}
