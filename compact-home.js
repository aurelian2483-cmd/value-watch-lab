'use strict';
// Saved slips remain in the standalone paper desk. The old right column is
// available only through an explicit compatibility link, never on entry.
if(new URLSearchParams(location.search).get('legacySlips')==='1'){
  document.documentElement.classList.remove('compact-no-paper');
}
