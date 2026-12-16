/*
 * Gridlock Holmes - lesson progress
 * ==================================
 * Every lesson is open to everyone. Passing a lesson's quiz records that one
 * lesson. A level counts as complete only when all 3 of its lessons are
 * passed, and a path only when all 9 are.
 *
 * Storage (localStorage, one object per level, prefixed with the student's
 * username when someone is logged in):
 *   gridlock-level-1            CSS path        (gridlock-level-2, -3 ...)
 *   gridlock-tailwind-level-1   Tailwind path
 *   gridlock-scss-level-1       SCSS path
 *   gridlock-js-level-1         JavaScript path
 *
 *   { "passed": [4, 6], "completed": 2 }
 *
 * "passed" lists the lesson numbers (1-9) passed in that level and is the
 * record that counts. "completed" is kept as the number of passed lessons so
 * saved progress files and progress bars keep working.
 *
 * Older records have only "completed". They were written while lessons had to
 * be taken in order, so "completed": N means the first N lessons of the level
 * were passed, and they are read that way. Nothing a student already has is lost.
 */
(function () {
  var PREFIX = {
    css: 'gridlock-',
    tailwind: 'gridlock-tailwind-',
    scss: 'gridlock-scss-',
    jscript: 'gridlock-js-'
  };
  var PATH_NAME = { css: 'CSS', tailwind: 'Tailwind', scss: 'SCSS', jscript: 'JavaScript' };
  var LEVELS = 3;
  var PER_LEVEL = 3;

  function currentStudent() {
    try {
      return JSON.parse(localStorage.getItem('gridlock-current-student') || 'null');
    } catch (e) {
      return null;
    }
  }

  function levelKey(path, level) {
    var key = PREFIX[path] + 'level-' + level;
    var student = currentStudent();
    return student && student.username ? student.username + '-' + key : key;
  }

  function firstLesson(level) { return (level - 1) * PER_LEVEL + 1; }
  function levelOf(lesson) { return Math.ceil(lesson / PER_LEVEL); }

  function normalise(raw, level) {
    var record = raw && typeof raw === 'object' ? raw : {};
    var first = firstLesson(level);
    var passed = [];

    if (Array.isArray(record.passed)) {
      record.passed.forEach(function (n) {
        n = parseInt(n, 10);
        if (n >= first && n < first + PER_LEVEL && passed.indexOf(n) === -1) passed.push(n);
      });
    } else {
      // Legacy record: lessons were taken in order, so N means the first N.
      var count = Math.max(0, Math.min(PER_LEVEL, parseInt(record.completed, 10) || 0));
      for (var i = 0; i < count; i++) passed.push(first + i);
    }

    passed.sort(function (a, b) { return a - b; });
    record.passed = passed;
    record.completed = passed.length;
    return record;
  }

  function readLevel(path, level) {
    var raw = null;
    try {
      raw = JSON.parse(localStorage.getItem(levelKey(path, level)) || 'null');
    } catch (e) {
      raw = null;
    }
    return normalise(raw, level);
  }

  function markPassed(path, lesson) {
    var level = levelOf(lesson);
    var record = readLevel(path, level);
    if (record.passed.indexOf(lesson) === -1) {
      record.passed.push(lesson);
      record.passed.sort(function (a, b) { return a - b; });
    }
    record.completed = record.passed.length;
    localStorage.setItem(levelKey(path, level), JSON.stringify(record));
    return record;
  }

  function hasPassed(path, lesson) {
    return readLevel(path, levelOf(lesson)).passed.indexOf(lesson) !== -1;
  }

  // Lessons not yet passed: in one level, or in the whole path when level is omitted.
  function outstanding(path, level) {
    var levels = level ? [level] : [1, 2, 3].slice(0, LEVELS);
    var left = [];
    levels.forEach(function (lvl) {
      var passed = readLevel(path, lvl).passed;
      for (var n = firstLesson(lvl); n < firstLesson(lvl) + PER_LEVEL; n++) {
        if (passed.indexOf(n) === -1) left.push(n);
      }
    });
    return left;
  }

  function isLevelComplete(path, level) { return outstanding(path, level).length === 0; }
  function isCourseComplete(path) { return outstanding(path).length === 0; }

  function lessonUrl(path, lesson) {
    return '/' + path + '/level-' + levelOf(lesson) + '/lesson' + lesson;
  }

  // Shows "Lesson N passed" and links to the lessons still left in the level
  // (or in the whole path when level is 0/omitted) inside the given element.
  function showOutstanding(el, path, lesson, level) {
    if (!el) return;
    var left = outstanding(path, level);
    var scope = level ? 'Level ' + level : 'the ' + PATH_NAME[path] + ' path';

    var box = document.createElement('div');
    box.className = 'quiz-result-box success';

    var title = document.createElement('p');
    title.className = 'result-title';
    title.textContent = 'Correct! Lesson ' + lesson + ' passed.';
    box.appendChild(title);

    var sub = document.createElement('p');
    sub.className = 'result-sub';
    sub.textContent = 'To complete ' + scope + ', you still need to pass ' +
      (left.length === 1 ? 'this lesson:' : 'these ' + left.length + ' lessons:');
    box.appendChild(sub);

    var list = document.createElement('ul');
    list.className = 'outstanding-lessons';
    left.forEach(function (n) {
      var li = document.createElement('li');
      var a = document.createElement('a');
      a.href = lessonUrl(path, n);
      a.textContent = 'Lesson ' + n;
      li.appendChild(a);
      list.appendChild(li);
    });
    box.appendChild(list);

    el.innerHTML = '';
    el.appendChild(box);
    el.classList.remove('hidden');
  }

  window.GHProgress = {
    readLevel: readLevel,
    markPassed: markPassed,
    hasPassed: hasPassed,
    outstanding: outstanding,
    isLevelComplete: isLevelComplete,
    isCourseComplete: isCourseComplete,
    lessonUrl: lessonUrl,
    showOutstanding: showOutstanding
  };
})();
