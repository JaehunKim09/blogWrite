import { spawn } from "node:child_process";

type BlogPlatform = "Naver" | "Tistory" | "Blogger";

type BlogPublishedNotification = {
  platform: BlogPlatform;
  title: string;
  blogIdentifier?: string;
  url?: string;
  publishedAt?: Date | string;
};

export type HermesNotificationResult =
  | { sent: true }
  | { sent: false; reason: string };

const DEFAULT_TIMEOUT_MS = 20_000;

function notificationsEnabled() {
  return !["false", "0", "no", "off"].includes(
    (process.env.HERMES_DISCORD_NOTIFY_ENABLED ?? "true").toLowerCase(),
  );
}

function formatPublishedAt(value?: Date | string) {
  const date = value instanceof Date ? value : value ? new Date(value) : new Date();

  if (Number.isNaN(date.getTime())) {
    return new Date().toISOString();
  }

  return new Intl.DateTimeFormat("ko-KR", {
    dateStyle: "medium",
    timeStyle: "medium",
    timeZone: "Asia/Seoul",
  }).format(date);
}

function buildMessage(input: BlogPublishedNotification) {
  return [
    "✅ 블로그 글 발행 완료",
    `플랫폼: ${input.platform}`,
    `제목: ${input.title}`,
    input.blogIdentifier ? `블로그: ${input.blogIdentifier}` : undefined,
    input.url ? `URL: ${input.url}` : undefined,
    `발행 시간: ${formatPublishedAt(input.publishedAt)}`,
  ]
    .filter((line): line is string => Boolean(line))
    .join("\n");
}

function notificationCommand(message: string) {
  const target = process.env.HERMES_DISCORD_TARGET?.trim() || "discord";
  const profileCommand =
    process.env.HERMES_PROFILE_COMMAND?.trim() ||
    "/home/kknuhet/.local/bin/personal";

  if (process.platform === "win32") {
    return {
      command: process.env.HERMES_WSL_COMMAND?.trim() || "wsl.exe",
      args: [
        "-d",
        process.env.HERMES_WSL_DISTRO?.trim() || "Ubuntu",
        "-u",
        process.env.HERMES_WSL_USER?.trim() || "kknuhet",
        "--exec",
        profileCommand,
        "send",
        "--to",
        target,
        message,
      ],
    };
  }

  return {
    command: profileCommand,
    args: ["send", "--to", target, message],
  };
}

export async function notifyHermesBlogPublished(
  input: BlogPublishedNotification,
): Promise<HermesNotificationResult> {
  if (!notificationsEnabled()) {
    return { sent: false, reason: "disabled" };
  }

  const { command, args } = notificationCommand(buildMessage(input));

  return new Promise((resolve) => {
    let settled = false;
    let stderr = "";
    const child = spawn(/* turbopackIgnore: true */ command, args, {
      shell: false,
      stdio: ["ignore", "ignore", "pipe"],
      windowsHide: true,
    });

    const finish = (result: HermesNotificationResult) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(result);
    };

    child.stderr?.on("data", (chunk: Buffer) => {
      stderr = (stderr + chunk.toString()).slice(-2_000);
    });

    child.on("error", (error) => finish({ sent: false, reason: error.message }));
    child.on("close", (code) => {
      if (code === 0) {
        finish({ sent: true });
        return;
      }

      finish({
        sent: false,
        reason: stderr.trim() || `Hermes notification exited with code ${code}`,
      });
    });

    const timer = setTimeout(() => {
      child.kill();
      finish({ sent: false, reason: "Hermes notification timed out" });
    }, DEFAULT_TIMEOUT_MS);
  });
}
