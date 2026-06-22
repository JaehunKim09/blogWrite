-- CreateTable
CREATE TABLE "BlogPost" (
    "id" TEXT NOT NULL PRIMARY KEY,
    "platform" TEXT NOT NULL,
    "blogIdentifier" TEXT,
    "title" TEXT NOT NULL,
    "content" TEXT NOT NULL,
    "tags" TEXT NOT NULL DEFAULT '[]',
    "imagePaths" TEXT NOT NULL DEFAULT '[]',
    "publishRequested" BOOLEAN NOT NULL DEFAULT false,
    "filled" BOOLEAN NOT NULL DEFAULT false,
    "published" BOOLEAN NOT NULL DEFAULT false,
    "status" TEXT NOT NULL DEFAULT 'REQUESTED',
    "editorUrl" TEXT,
    "errorMessage" TEXT,
    "writtenAt" DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "updatedAt" DATETIME NOT NULL
);

-- CreateIndex
CREATE INDEX "BlogPost_platform_writtenAt_idx" ON "BlogPost"("platform", "writtenAt");

-- CreateIndex
CREATE INDEX "BlogPost_status_idx" ON "BlogPost"("status");
