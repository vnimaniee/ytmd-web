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
        button: 'Search',
        searching: 'Searching...',
        resolveError: 'Could not load an album from that link or ID.',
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
        button: '검색',
        searching: '검색 중...',
        resolveError: '해당 링크 또는 ID에서 앨범을 불러올 수 없습니다.',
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
