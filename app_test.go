package main

import (
	"os"
	"path/filepath"
	"testing"
)

func TestReadResumeFileReturnsContentAndMetadata(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "resume.txt")
	if err := os.WriteFile(path, []byte("Priya Sharma"), 0o600); err != nil {
		t.Fatal(err)
	}

	res, err := readResumeFile(path)
	if err != nil {
		t.Fatalf("readResumeFile: %v", err)
	}
	if res["content"] != "Priya Sharma" || res["fileName"] != "resume.txt" {
		t.Fatalf("unexpected result: %#v", res)
	}
	if res["size"] != len("Priya Sharma") {
		t.Fatalf("size = %v, want %d", res["size"], len("Priya Sharma"))
	}
}

// Regression: an unreadable file was reported as a successful selection with empty content.
func TestReadResumeFileReportsReadFailure(t *testing.T) {
	missing := filepath.Join(t.TempDir(), "does-not-exist.pdf")
	res, err := readResumeFile(missing)
	if err == nil {
		t.Fatalf("expected an error for a missing file, got result %#v", res)
	}
	if res != nil {
		t.Fatalf("expected no result on failure, got %#v", res)
	}
}
