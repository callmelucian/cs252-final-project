import type { VideoItem } from '../types';
import videoIconSvg from '../assets/video-icon.svg';
import checkIconSvg from '../assets/check.svg';
import trashIconSvg from '../assets/trash.svg';

export interface VideoListProps {
  videos: VideoItem[];
  onSelectVideo: (video: VideoItem) => void;
  onToggleCheck: (video: VideoItem) => void;
  onDeleteVideo: (video: VideoItem) => void;
  onToggleSelectAll: () => void;
  onUploadVideo: (file: File) => void;
}

export function createVideoListComponent(props: VideoListProps): {
  element: HTMLElement;
  updateVideos: (videos: VideoItem[]) => void;
} {
  const container = document.createElement('div');
  container.className = 'data-input-panel';
  container.setAttribute('data-node-id', '6:7');
  container.setAttribute('data-name', 'Data Input Layout');

  // Hidden File Input
  const fileInput = document.createElement('input');
  fileInput.type = 'file';
  fileInput.accept = 'video/*';
  fileInput.style.display = 'none';
  fileInput.addEventListener('change', (e) => {
    const target = e.target as HTMLInputElement;
    if (target.files && target.files.length > 0) {
      props.onUploadVideo(target.files[0]);
      target.value = '';
    }
  });
  container.appendChild(fileInput);

  // Upload Button Container
  const uploadContainer = document.createElement('div');
  uploadContainer.className = 'upload-btn-container';

  const uploadBtn = document.createElement('button');
  uploadBtn.type = 'button';
  uploadBtn.className = 'upload-button';
  uploadBtn.setAttribute('data-node-id', '27:3');
  uploadBtn.setAttribute('data-name', 'Upload Button');

  const uploadText = document.createElement('span');
  uploadText.className = 'upload-button-text';
  uploadText.setAttribute('data-node-id', '27:5');
  uploadText.textContent = 'UPLOAD VIDEO';

  uploadBtn.appendChild(uploadText);
  uploadBtn.addEventListener('click', () => {
    fileInput.click();
  });
  uploadContainer.appendChild(uploadBtn);
  container.appendChild(uploadContainer);

  // Divider
  const divider = document.createElement('div');
  divider.className = 'panel-divider';
  divider.setAttribute('data-node-id', '27:6');
  container.appendChild(divider);

  // Select All Row (Node 63:4)
  const selectAllRow = document.createElement('div');
  selectAllRow.className = 'select-all-row';
  selectAllRow.setAttribute('data-node-id', '63:4');
  selectAllRow.setAttribute('data-name', 'Select All Row');

  const selectAllLabel = document.createElement('span');
  selectAllLabel.className = 'select-all-text';
  selectAllLabel.setAttribute('data-node-id', '63:5');
  selectAllLabel.textContent = 'Select all';

  const selectAllCheckbox = document.createElement('div');
  selectAllCheckbox.className = 'select-all-checkbox';
  selectAllCheckbox.setAttribute('data-node-id', '63:6');
  selectAllCheckbox.setAttribute('data-name', 'Select All Checkbox');

  selectAllRow.appendChild(selectAllLabel);
  selectAllRow.appendChild(selectAllCheckbox);

  selectAllRow.addEventListener('click', () => {
    props.onToggleSelectAll();
  });

  container.appendChild(selectAllRow);

  // Video List Container
  const listEl = document.createElement('div');
  listEl.className = 'video-list';
  container.appendChild(listEl);

  function renderList(videos: VideoItem[]) {
    // Update Select All Checkbox state
    const allSelected = videos.length > 0 && videos.every((v) => v.selected);
    if (allSelected) {
      selectAllCheckbox.classList.add('checked');
      selectAllCheckbox.innerHTML = `<img src="${checkIconSvg}" class="control-icon" style="filter: brightness(0);" alt="All Checked" />`;
    } else {
      selectAllCheckbox.classList.remove('checked');
      selectAllCheckbox.innerHTML = '';
    }

    listEl.innerHTML = '';

    if (videos.length === 0) {
      const emptyEl = document.createElement('div');
      emptyEl.className = 'empty-list-state';
      emptyEl.textContent = 'No lectures uploaded yet. Click "UPLOAD VIDEO" to get started.';
      listEl.appendChild(emptyEl);
      return;
    }

    videos.forEach((video) => {
      const itemEl = document.createElement('div');
      itemEl.className = `video-item ${video.selected ? 'selected' : ''}`;
      itemEl.setAttribute('data-node-id', `video-${video.id}`);
      itemEl.setAttribute('data-name', video.title);

      // Video Icon Box
      const iconWrapper = document.createElement('div');
      iconWrapper.className = 'video-icon-wrapper';
      const iconImg = document.createElement('img');
      iconImg.src = videoIconSvg;
      iconImg.className = 'video-icon';
      iconImg.alt = 'video icon';
      iconWrapper.appendChild(iconImg);

      // Video Info
      const infoWrapper = document.createElement('div');
      infoWrapper.className = 'video-info';

      const titleEl = document.createElement('div');
      titleEl.className = 'video-title';
      titleEl.textContent = video.title;

      const durationEl = document.createElement('div');
      durationEl.className = 'video-duration';
      durationEl.textContent = video.duration;

      infoWrapper.appendChild(titleEl);
      infoWrapper.appendChild(durationEl);

      // Video Controls (Node 63:7)
      const controlsWrapper = document.createElement('div');
      controlsWrapper.className = 'video-controls';
      controlsWrapper.setAttribute('data-node-id', '63:7');
      controlsWrapper.setAttribute('data-name', 'Video Controls');

      // Check / Select Button (Node 63:8)
      const selectBtn = document.createElement('button');
      selectBtn.type = 'button';
      selectBtn.className = `control-btn select-btn ${video.selected ? 'active' : ''}`;
      selectBtn.setAttribute('data-node-id', '63:8');
      selectBtn.setAttribute('data-name', 'Select Input');
      selectBtn.title = video.selected ? 'Deselect video' : 'Select video';

      const checkIcon = document.createElement('img');
      checkIcon.src = checkIconSvg;
      checkIcon.className = 'control-icon';
      checkIcon.alt = 'check';
      selectBtn.appendChild(checkIcon);

      selectBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        props.onToggleCheck(video);
      });

      // Remove / Delete Button (Node 63:10)
      const removeBtn = document.createElement('button');
      removeBtn.type = 'button';
      removeBtn.className = 'control-btn remove-btn';
      removeBtn.setAttribute('data-node-id', '63:10');
      removeBtn.setAttribute('data-name', 'Remove Video');
      removeBtn.title = 'Remove video';

      const trashIcon = document.createElement('img');
      trashIcon.src = trashIconSvg;
      trashIcon.className = 'control-icon';
      trashIcon.alt = 'remove';
      removeBtn.appendChild(trashIcon);

      removeBtn.addEventListener('click', (e) => {
        e.stopPropagation();
        props.onDeleteVideo(video);
      });

      controlsWrapper.appendChild(selectBtn);
      controlsWrapper.appendChild(removeBtn);

      itemEl.appendChild(iconWrapper);
      itemEl.appendChild(infoWrapper);
      itemEl.appendChild(controlsWrapper);

      itemEl.addEventListener('click', () => {
        props.onSelectVideo(video);
      });

      listEl.appendChild(itemEl);
    });
  }

  renderList(props.videos);

  return {
    element: container,
    updateVideos: (videos: VideoItem[]) => {
      renderList(videos);
    },
  };
}
