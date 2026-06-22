-- RedefineTables
PRAGMA defer_foreign_keys=ON;
PRAGMA foreign_keys=OFF;
CREATE TABLE "new_BlogPost" (
    "id" TEXT NOT NULL PRIMARY KEY,
    "contentType" TEXT NOT NULL DEFAULT 'GENERAL',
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
INSERT INTO "new_BlogPost" ("blogIdentifier", "content", "editorUrl", "errorMessage", "filled", "id", "imagePaths", "platform", "publishRequested", "published", "status", "tags", "title", "updatedAt", "writtenAt") SELECT "blogIdentifier", "content", "editorUrl", "errorMessage", "filled", "id", "imagePaths", "platform", "publishRequested", "published", "status", "tags", "title", "updatedAt", "writtenAt" FROM "BlogPost";
DROP TABLE "BlogPost";
ALTER TABLE "new_BlogPost" RENAME TO "BlogPost";
CREATE INDEX "BlogPost_platform_writtenAt_idx" ON "BlogPost"("platform", "writtenAt");
CREATE INDEX "BlogPost_contentType_writtenAt_idx" ON "BlogPost"("contentType", "writtenAt");
CREATE INDEX "BlogPost_status_idx" ON "BlogPost"("status");
PRAGMA foreign_keys=ON;
PRAGMA defer_foreign_keys=OFF;
