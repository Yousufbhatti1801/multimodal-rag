export function buildFilenameMap(files: File[]): Map<string, File> {
  const map = new Map<string, File>();
  for (const file of files) {
    map.set(file.name, file);
  }
  return map;
}

function basename(path: string): string {
  return path.split(/[\\/]/).pop() ?? path;
}

/**
 * Resolves a server-side image_path (temp-dir path, not a browser URL) back
 * to the original File the browser uploaded, by matching basenames — the
 * backend writes `dest = tmp_dir / photo.filename`, so the temp path's
 * basename equals the original File.name.
 */
export function resolveFileForImagePath(
  fileMap: Map<string, File>,
  imagePath: string
): File | undefined {
  return fileMap.get(basename(imagePath));
}
