const VIDEO_READY_TIMEOUT_MS = 4000;

function waitForVideo(video: HTMLVideoElement): Promise<void> {
  if (video.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA) {
    return Promise.resolve();
  }
  return new Promise((resolve, reject) => {
    const timeoutId = window.setTimeout(
      () => reject(new Error("카메라 화면을 준비하지 못했어요.")),
      VIDEO_READY_TIMEOUT_MS,
    );
    video.onloadeddata = () => {
      window.clearTimeout(timeoutId);
      resolve();
    };
    video.onerror = () => {
      window.clearTimeout(timeoutId);
      reject(new Error("카메라 화면을 읽지 못했어요."));
    };
  });
}

function canvasToBlob(canvas: HTMLCanvasElement): Promise<Blob> {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => (blob ? resolve(blob) : reject(new Error("카메라 이미지를 만들지 못했어요."))),
      "image/jpeg",
      0.85,
    );
  });
}

export async function captureWebcamFrame(): Promise<Blob> {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error("카메라를 사용할 수 없어요.");
  }

  const stream = await navigator.mediaDevices.getUserMedia({
    video: {
      facingMode: "user",
      width: { ideal: 640 },
      height: { ideal: 480 },
    },
    audio: false,
  });
  const video = document.createElement("video");

  try {
    video.muted = true;
    video.playsInline = true;
    video.autoplay = true;
    video.setAttribute("aria-hidden", "true");
    video.style.cssText =
      "position:fixed;width:1px;height:1px;opacity:0;pointer-events:none;left:-9999px;top:-9999px";
    video.srcObject = stream;
    document.body.appendChild(video);
    await Promise.all([video.play(), waitForVideo(video)]);

    const canvas = document.createElement("canvas");
    canvas.width = video.videoWidth || 640;
    canvas.height = video.videoHeight || 480;
    const context = canvas.getContext("2d");
    if (!context) throw new Error("카메라 이미지를 만들지 못했어요.");
    context.drawImage(video, 0, 0, canvas.width, canvas.height);
    return await canvasToBlob(canvas);
  } finally {
    video.pause();
    video.srcObject = null;
    video.remove();
    stream.getTracks().forEach((track) => track.stop());
  }
}
