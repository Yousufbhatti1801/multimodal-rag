import { useEffect, useRef, useState } from "react";

interface PhotoDropzoneProps {
  files: File[];
  onChange: (files: File[]) => void;
}

export function PhotoDropzone({ files, onChange }: PhotoDropzoneProps) {
  const [dragOver, setDragOver] = useState(false);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const previewUrls = useRef<Map<File, string>>(new Map());

  // Revoke URLs for files no longer selected. Creation happens lazily in
  // previewUrl() during render, not here — doing it in an effect would race
  // with StrictMode's mount/cleanup/re-mount double-invoke and could revoke
  // a URL an already-rendered <img> is still pointing at.
  useEffect(() => {
    const cache = previewUrls.current;
    for (const [file, url] of cache) {
      if (!files.includes(file)) {
        URL.revokeObjectURL(url);
        cache.delete(file);
      }
    }
  }, [files]);

  useEffect(() => {
    const cache = previewUrls.current;
    return () => {
      for (const url of cache.values()) URL.revokeObjectURL(url);
      cache.clear();
    };
  }, []);

  function previewUrl(file: File): string {
    let url = previewUrls.current.get(file);
    if (!url) {
      url = URL.createObjectURL(file);
      previewUrls.current.set(file, url);
    }
    return url;
  }

  function addFiles(newFiles: FileList | null) {
    if (!newFiles) return;
    onChange([...files, ...Array.from(newFiles)]);
  }

  function removeFile(index: number) {
    onChange(files.filter((_, i) => i !== index));
  }

  return (
    <div>
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          addFiles(e.dataTransfer.files);
        }}
        onClick={() => inputRef.current?.click()}
        style={{
          border: `2px dashed ${dragOver ? "#2563eb" : "#9ca3af"}`,
          borderRadius: 8,
          padding: 20,
          textAlign: "center",
          cursor: "pointer",
          background: dragOver ? "#eff6ff" : undefined,
        }}
      >
        Drop photos here or click to select
        <input
          ref={inputRef}
          type="file"
          accept="image/*"
          multiple
          hidden
          onChange={(e) => addFiles(e.target.files)}
        />
      </div>

      {files.length > 0 && (
        <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginTop: 8 }}>
          {files.map((file, i) => (
            <div key={i} style={{ position: "relative" }}>
              <img
                src={previewUrl(file)}
                alt={file.name}
                style={{ width: 80, height: 80, objectFit: "cover", borderRadius: 4 }}
              />
              <button
                type="button"
                onClick={() => removeFile(i)}
                aria-label={`Remove ${file.name}`}
                style={{ position: "absolute", top: -6, right: -6 }}
              >
                ×
              </button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
