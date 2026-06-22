import { PrismaClient } from "@prisma/client";

const db = new PrismaClient();

try {
  const [posts, revisions, schedulerRuns, blogPosts] = await Promise.all([
    db.post.count(),
    db.postRevision.count(),
    db.schedulerRun.count(),
    db.blogPost.count(),
  ]);

  console.log(
    JSON.stringify(
      {
        연결: "성공",
        글: posts,
        수정이력: revisions,
        스케줄실행: schedulerRuns,
        블로그작성기록: blogPosts,
      },
      null,
      2,
    ),
  );
} finally {
  await db.$disconnect();
}
