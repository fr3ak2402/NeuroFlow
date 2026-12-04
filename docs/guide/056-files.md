# Files

**Files** has two tabs: **Browse** (this part) and [Project](project-and-settings.md#project). **Browse** shows the files of the project folder: recordings, configuration, models, outputs of workflows and benchmarks. Upload new data, look into files, and tidy up.

![A CSV output of a workflow](../files.png)

## Finding your way

- On the left: the **project folder** and its usual folders (*Data*, *Configuration*, *Models*, *Outputs*, as far as they exist), and the **Trash** at the bottom.
- The path above the list goes back to any parent folder. Click a folder name (or double-click the row) to open it.
- **Search the project** finds files and folders by name in the whole project.
- The eye shows hidden files and folders (those starting with a dot, such as `.neuroflow` with the node positions and jobs).
- Click the column titles to sort by name, kind, size or date.

Folders linked into the project (a symbolic link to a data drive) work like normal folders.

## Uploading

- **Upload files** or **Upload folder** at the top right, or drop files and folders onto the list: they go into the folder you are in. Dropped folders keep their structure.
- Large recordings are streamed to disk, so their size only depends on the free space. The upload window at the bottom right shows the progress; the × cancels an upload, and a cancelled upload leaves nothing behind.
- A file that exists already is not replaced unless you choose **Replace** (or **Skip**).

## A file

Click a file to see it on the right, with its kind, size and date:

| Kind | Preview | Buttons |
|---|---|---|
| Recording (`.h5`, `.raw`) | length, sensor size, format, whether it can seek | **Live view** opens it in the [live view](live-view.md) |
| Model, weights | – | **Network** opens it on the [Networks](networks.md) page |
| Table (`.csv`) | the first 200 rows and the number of rows | |
| JSON, text | the content (the first 256 KB) | `agents.json`, `frames.json`, `cameras.json`: **Edit in Config**; `workflows.json`: **Workflows** |
| Image, video | the picture or the video | |

**Download**, **Rename** and **Delete** are there for every file.

## Several files

Tick files (or `Ctrl` / `Cmd` + click) to **Move**, **Delete** or, for one file, **Download** and **Rename** them. **New folder** is the folder button above the list.

## The trash

**Delete** moves files and folders to the trash (`.neuroflow/trash` in the project), not away for good. In **Trash**, **Restore** puts a file back where it was; **Empty the trash** deletes everything in it for good.
