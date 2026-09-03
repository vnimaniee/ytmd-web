import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

const resources = {
  en: {
    translation: {
      appTitle: 'YT Music Downloader',
      logout: 'Logout',
      common: { close: 'Close' },
      login: {
        username: 'Username',
        password: 'Password',
        submit: 'Sign in',
        error: 'Invalid username or password.',
      },
      search: {
        placeholder: 'Album name, or paste a YT Music link / ID...',
        artistPlaceholder: 'Artist name...',
        button: 'Search',
        searching: 'Searching...',
        noResults: 'No results found',
        resolveError: 'Could not load an album from that link or ID.',
        modeAlbum: 'Albums',
        modeArtist: 'Artists',
        singleHint:
          "Single-track singles may not show up in album search — try the 'Artists' tab or paste a link / ID.",
      },
      artist: {
        backToList: '← Artists',
        empty: 'No artists found.',
        discographyOf: 'Releases by {{name}}',
      },
      table: { title: 'Title', artist: 'Artist', year: 'Year', type: 'Type', duration: 'Duration' },
      album: {
        selectPrompt: 'Select an album to see details',
        loading: 'Loading album details...',
        notAvailable: 'This album is not available for download.',
        imageNotAvailable: 'Image not available',
        artQuality: 'Quality:',
        openArt: 'Open album art',
        qualityLow: 'Low',
        qualityMedium: 'Medium',
        qualityHigh: 'High',
        qualityOriginal: 'Original',
      },
      controls: { format: 'Format:', download: 'Download' },
      progress: {
        title: 'Downloading...',
        preparing: 'Preparing to download...',
        cancel: 'Cancel',
        done: 'Download complete.',
        download: 'Download again',
        cancelled: 'Download cancelled.',
        error: 'An error occurred during processing.',
      },
      player: {
        play: 'Play',
        pause: 'Pause',
        prev: 'Previous track',
        next: 'Next track',
        close: 'Close player',
        loading: 'Loading...',
        error: 'Could not play this track.',
      },
    },
  },
  ko: {
    translation: {
      appTitle: 'YT Music Downloader',
      logout: '로그아웃',
      common: { close: '닫기' },
      login: {
        username: '아이디',
        password: '비밀번호',
        submit: '로그인',
        error: '아이디 또는 비밀번호가 올바르지 않습니다.',
      },
      search: {
        placeholder: '앨범 이름, 또는 YT Music 링크 / ID 붙여넣기...',
        artistPlaceholder: '아티스트 이름...',
        button: '검색',
        searching: '검색 중...',
        noResults: '검색 결과 없음',
        resolveError: '해당 링크 또는 ID에서 앨범을 불러올 수 없습니다.',
        modeAlbum: '앨범',
        modeArtist: '아티스트',
        singleHint:
          "트랙 1개짜리 싱글은 앨범 검색에 안 나올 수 있어요. '아티스트' 검색이나 링크 / ID 붙여넣기를 이용하세요.",
      },
      artist: {
        backToList: '← 아티스트 목록',
        empty: '아티스트를 찾을 수 없습니다.',
        discographyOf: '{{name}}의 음반',
      },
      table: { title: '제목', artist: '아티스트', year: '연도', type: '유형', duration: '길이' },
      album: {
        selectPrompt: '앨범을 선택하면 상세 정보가 표시됩니다',
        loading: '앨범 정보를 불러오는 중...',
        notAvailable: '이 앨범은 다운로드할 수 없습니다.',
        imageNotAvailable: '이미지를 불러올 수 없습니다',
        artQuality: '화질:',
        openArt: '앨범 아트 열기',
        qualityLow: '저화질',
        qualityMedium: '중간',
        qualityHigh: '고화질',
        qualityOriginal: '원본',
      },
      controls: { format: '포맷:', download: '다운로드' },
      progress: {
        title: '다운로드 중...',
        preparing: '다운로드 준비 중...',
        cancel: '취소',
        done: '다운로드 완료.',
        download: '다시 다운로드',
        cancelled: '다운로드가 취소되었습니다.',
        error: '처리 중 오류가 발생했습니다.',
      },
      player: {
        play: '재생',
        pause: '일시정지',
        prev: '이전 곡',
        next: '다음 곡',
        close: '플레이어 닫기',
        loading: '불러오는 중...',
        error: '이 곡을 재생할 수 없습니다.',
      },
    },
  },
}

const initialLang =
  typeof navigator !== 'undefined' && navigator.language && navigator.language.startsWith('ko')
    ? 'ko'
    : 'en'

i18n.use(initReactI18next).init({
  resources,
  lng: initialLang,
  fallbackLng: 'en',
  interpolation: { escapeValue: false },
})

export default i18n
