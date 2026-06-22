import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import path from "node:path";

type SchedulerState = {
  started: boolean;
  timer: NodeJS.Timeout | null;
  running: boolean;
};

type IssueResult = {
  selectedIssue: string;
  naverTitle: string;
  naverPost: string;
  tistoryTitle: string;
  tistoryPost: string;
  bloggerLabels: string[];
};

type IssueImageResult = {
  imagePath?: string;
  imageUrl?: string;
  error?: string;
};

const globalScheduler = globalThis as typeof globalThis & {
  __autoIssueScheduler?: SchedulerState;
};

const statePath = path.join(process.cwd(), ".auto-issue-scheduler", "state.json");

export function startAutoIssueScheduler() {
  const scheduler =
    globalScheduler.__autoIssueScheduler ??
    (globalScheduler.__autoIssueScheduler = {
      started: false,
      timer: null,
      running: false
    });

  if (scheduler.started) {
    return getSchedulerStatus("already started");
  }

  scheduler.started = true;
  scheduler.timer = setInterval(() => {
    void tickScheduler(scheduler);
  }, 30_000);
  void tickScheduler(scheduler);

  return getSchedulerStatus("started");
}

export function getSchedulerStatus(message = "ready") {
  return {
    message,
    enabled: isEnabled(),
    time: process.env.AUTO_ISSUE_TIME || "",
    targets: getTargets(),
    running: globalScheduler.__autoIssueScheduler?.running ?? false
  };
}

async function tickScheduler(scheduler: SchedulerState) {
  if (!isEnabled() || scheduler.running) {
    return;
  }

  const scheduledTime = parseScheduledTime(process.env.AUTO_ISSUE_TIME);

  if (!scheduledTime) {
    return;
  }

  const now = getKoreaNow();

  if (now.hours !== scheduledTime.hours || now.minutes !== scheduledTime.minutes) {
    return;
  }

  if (hasRunToday(now.dateKey)) {
    return;
  }

  scheduler.running = true;

  try {
    await runAutoIssueJob();
    markRunToday(now.dateKey);
  } catch (error) {
    console.error("[auto-issue-scheduler] job failed", error);
  } finally {
    scheduler.running = false;
  }
}

async function runAutoIssueJob() {
  console.log("[auto-issue-scheduler] start issue generation");
  const baseUrl = process.env.AUTO_ISSUE_BASE_URL || "http://localhost:3000";
  const generateResponse = await fetch(`${baseUrl}/api/issues/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      focus: process.env.AUTO_ISSUE_FOCUS || "",
      avoid:
        process.env.AUTO_ISSUE_AVOID ||
        "정치적 갈등, 사건사고 자극적 내용, 확인되지 않은 루머"
    })
  });

  const generated = (await generateResponse.json()) as IssueResult & { error?: string };

  if (!generateResponse.ok) {
    throw new Error(generated.error || "Issue generation failed.");
  }

  console.log(`[auto-issue-scheduler] generated issue: ${generated.selectedIssue}`);
  const targets = getTargets();
  const imagePaths = await generateIssueImage(baseUrl, generated);

  if (targets.includes("naver")) {
    await openNaverDraft(baseUrl, generated, imagePaths);
  }
}

async function generateIssueImage(baseUrl: string, generated: IssueResult) {
  if (process.env.AUTO_ISSUE_IMAGE_ENABLED === "false") {
    return [];
  }

  const response = await fetch(`${baseUrl}/api/issues/image`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      issue: generated.selectedIssue,
      title: generated.naverTitle,
      article: generated.naverPost
    })
  }).catch((error) => {
    console.error("[auto-issue-scheduler] image request failed", error);
    return null;
  });

  if (!response) {
    return [];
  }

  const image = (await response.json().catch(() => ({}))) as IssueImageResult;

  if (!response.ok || !image.imagePath) {
    console.error("[auto-issue-scheduler] image generation failed", image.error || response.status);
    return [];
  }

  console.log(`[auto-issue-scheduler] generated image: ${image.imagePath}`);
  return [image.imagePath];
}

async function openNaverDraft(baseUrl: string, generated: IssueResult, imagePaths: string[]) {
  const publish = shouldAutoPublish();
  const response = await fetch(`${baseUrl}/api/naver/write`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      blogId: process.env.AUTO_NAVER_BLOG_ID || process.env.NAVER_BLOG_ID || "kknuhet",
      title: generated.naverTitle,
      body: generated.naverPost,
      imagePaths,
      categoryName: "AI뉴스로드",
      publish
    })
  });
  console.log(`[auto-issue-scheduler] naver ${publish ? "publish" : "write"} status=${response.status}`);
}

async function openTistoryDraft(baseUrl: string, generated: IssueResult, imagePaths: string[]) {
  const publish = shouldAutoPublish();
  const response = await fetch(`${baseUrl}/api/tistory/write`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      blogName: process.env.AUTO_TISTORY_BLOG_NAME || process.env.TISTORY_BLOG_NAME || "hoonistyload",
      title: generated.tistoryTitle,
      body: generated.tistoryPost,
      tags: extractHashtags(generated.tistoryPost),
      imagePaths,
      categoryName: "AI뉴스로드",
      publish
    })
  });
  console.log(`[auto-issue-scheduler] tistory ${publish ? "publish" : "write"} status=${response.status}`);
}

function isEnabled() {
  return process.env.AUTO_ISSUE_ENABLED === "true";
}

function shouldAutoPublish() {
  return process.env.AUTO_ISSUE_PUBLISH_ENABLED === "true";
}

function getTargets() {
  const raw = process.env.AUTO_ISSUE_TARGETS || "naver";
  return raw
    .split(",")
    .map((target) => target.trim().toLowerCase())
    .filter((target): target is "naver" => target === "naver");
}

function parseScheduledTime(value?: string) {
  const match = value?.trim().match(/^(\d{1,2}):(\d{2})$/);

  if (!match) {
    return null;
  }

  const hours = Number(match[1]);
  const minutes = Number(match[2]);

  if (hours < 0 || hours > 23 || minutes < 0 || minutes > 59) {
    return null;
  }

  return { hours, minutes };
}

function getKoreaNow() {
  const koreaNow = new Date(new Date().toLocaleString("en-US", { timeZone: "Asia/Seoul" }));
  const year = koreaNow.getFullYear();
  const month = String(koreaNow.getMonth() + 1).padStart(2, "0");
  const day = String(koreaNow.getDate()).padStart(2, "0");

  return {
    dateKey: `${year}-${month}-${day}`,
    hours: koreaNow.getHours(),
    minutes: koreaNow.getMinutes()
  };
}

function hasRunToday(dateKey: string) {
  try {
    const state = JSON.parse(readFileSync(statePath, "utf8")) as { lastRunDate?: string };
    return state.lastRunDate === dateKey;
  } catch {
    return false;
  }
}

function markRunToday(dateKey: string) {
  mkdirSync(path.dirname(statePath), { recursive: true });
  writeFileSync(statePath, JSON.stringify({ lastRunDate: dateKey }, null, 2));
}

function extractHashtags(text: string) {
  const matches = text.match(/#[^\s#]+/g) ?? [];
  return matches.map((tag) => tag.replace(/^#/, "")).filter(Boolean);
}
