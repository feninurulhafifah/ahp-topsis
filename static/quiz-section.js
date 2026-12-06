// ==========================================
// KUESIONER DI HALAMAN UTAMA (index.html, #kuesioner)
// Logika dipindah dari quiz.js (dulu halaman quiz.html):
// 12 pertanyaan, skala 1-5, dan format jawaban yang dikirim
// ke /submit-questionnaire TIDAK berubah.
// Ditambah animasi flip kartu saat pindah pertanyaan.
// ==========================================
(function () {
  "use strict";

  // ==========================================
  // DATA PERTANYAAN KUESIONER AHP-TOPSIS
  // ==========================================
  var questions = [
    // KRITERIA 1: MINAT
    { criterion: "MINAT", alternative: "Artificial Intelligence",
      text: "Seberapa besar minat Anda mempelajari Artificial Intelligence, Machine Learning, Deep Learning, dan pengembangan sistem cerdas?" },
    { criterion: "MINAT", alternative: "Software Development",
      text: "Seberapa besar minat Anda merancang dan membangun aplikasi, website, atau perangkat lunak?" },
    { criterion: "MINAT", alternative: "Computer Network",
      text: "Seberapa besar minat Anda mempelajari jaringan komputer, konfigurasi perangkat jaringan, server, dan keamanan jaringan?" },

    // KRITERIA 2: KETERTARIKAN TEKNOLOGI
    { criterion: "KETERTARIKAN TEKNOLOGI", alternative: "Artificial Intelligence",
      text: "Seberapa tinggi ketertarikan Anda mengikuti perkembangan teknologi AI dan memanfaatkannya untuk menyelesaikan masalah?" },
    { criterion: "KETERTARIKAN TEKNOLOGI", alternative: "Software Development",
      text: "Seberapa tinggi ketertarikan Anda menggunakan bahasa pemrograman, framework, serta tools pengembangan aplikasi?" },
    { criterion: "KETERTARIKAN TEKNOLOGI", alternative: "Computer Network",
      text: "Seberapa tinggi ketertarikan Anda mempelajari teknologi jaringan, cloud, server, dan keamanan infrastruktur?" },

    // KRITERIA 3: PENGALAMAN / PROJECT
    { criterion: "PENGALAMAN / PROJECT", alternative: "Artificial Intelligence",
      text: "Seberapa banyak pengalaman Anda mengerjakan tugas, latihan, atau project yang berkaitan dengan AI, Machine Learning, atau pengolahan data?" },
    { criterion: "PENGALAMAN / PROJECT", alternative: "Software Development",
      text: "Seberapa banyak pengalaman Anda membuat aplikasi, website, sistem informasi, atau project pemrograman?" },
    { criterion: "PENGALAMAN / PROJECT", alternative: "Computer Network",
      text: "Seberapa banyak pengalaman Anda melakukan konfigurasi jaringan, pengelolaan server, simulasi jaringan, atau troubleshooting?" },

    // KRITERIA 4: ORIENTASI KARIER
    { criterion: "ORIENTASI KARIER", alternative: "Artificial Intelligence",
      text: "Seberapa kuat keinginan Anda berkarier di bidang AI, misalnya sebagai AI Specialist, AI Engineer, atau Data Scientist?" },
    { criterion: "ORIENTASI KARIER", alternative: "Software Development",
      text: "Seberapa kuat keinginan Anda berkarier sebagai Software Engineer, Web Developer, atau System Analyst?" },
    { criterion: "ORIENTASI KARIER", alternative: "Computer Network",
      text: "Seberapa kuat keinginan Anda berkarier sebagai Network Engineer, Computer Network Specialist, atau IT Support/Consultant?" }
  ];

  // ==========================================
  // SKALA PENILAIAN
  // ==========================================
  var scale = [
    { value: 1, label: "1 \u2014 Sangat Rendah" },
    { value: 2, label: "2 \u2014 Rendah" },
    { value: 3, label: "3 \u2014 Sedang" },
    { value: 4, label: "4 \u2014 Tinggi" },
    { value: 5, label: "5 \u2014 Sangat Tinggi" }
  ];

  var card = document.getElementById("quizCard");
  var questionNumber = document.getElementById("questionNumber");
  var criterionName = document.getElementById("criterionName");
  var questionText = document.getElementById("questionText");
  var answerList = document.getElementById("answerList");
  var progressTrack = document.getElementById("progressTrack");
  var validationMessage = document.getElementById("validationMessage");
  var backBtn = document.getElementById("backBtn");
  var nextBtn = document.getElementById("nextBtn");
  var closeBtn = document.getElementById("closeQuiz");
  var form = document.getElementById("quizForm");
  var hidden = document.getElementById("answersJson");
  if (!card || !form) return;

  var currentIndex = 0;
  var answers = {};
  var busy = false;       // kartu sedang flip / form sedang dikirim
  var submitted = false;
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function pad(n) { return n < 10 ? "0" + n : "" + n; }

  // ==========================================
  // MENAMPILKAN PROGRESS (12 segmen)
  // ==========================================
  function renderProgress() {
    progressTrack.innerHTML = questions.map(function (_, i) {
      return '<span class="progress-step' +
        (i < currentIndex ? " done" : "") +
        (i === currentIndex ? " active" : "") + '"></span>';
    }).join("");
  }

  // ==========================================
  // MENAMPILKAN PERTANYAAN
  // ==========================================
  function renderQuestion() {
    var q = questions[currentIndex];

    questionNumber.textContent =
      "QUESTION " + pad(currentIndex + 1) + " / " + questions.length;
    criterionName.textContent = "KRITERIA " + q.criterion;
    questionText.textContent = q.text;
    answerList.innerHTML = "";

    scale.forEach(function (option) {
      var label = document.createElement("label");
      label.className = "answer-option";

      var input = document.createElement("input");
      input.type = "radio";
      input.name = "question_" + (currentIndex + 1);
      input.value = option.value;
      input.checked = answers[currentIndex] === option.value;
      input.addEventListener("change", function () {
        answers[currentIndex] = option.value;
        validationMessage.textContent = "";
      });

      var radio = document.createElement("span");
      radio.className = "custom-radio";

      var text = document.createElement("span");
      text.textContent = option.label;

      label.append(input, radio, text);
      answerList.appendChild(label);
    });

    backBtn.disabled = currentIndex === 0;
    nextBtn.innerHTML = currentIndex === questions.length - 1
      ? 'Lihat Hasil <span aria-hidden="true">\u2713</span>'
      : 'Next <span aria-hidden="true">\u2192</span>';

    renderProgress();
  }

  // ==========================================
  // ANIMASI FLIP KARTU
  // Kartu memutar ke samping (rotateY) sampai hampir tegak
  // lurus, isi diganti di tengah putaran, lalu kartu memutar
  // kembali. Tanpa animasi bila prefers-reduced-motion.
  // ==========================================
  function flipTo(index, direction, done) {
    if (reduceMotion || !card.animate) {
      currentIndex = index;
      renderQuestion();
      if (done) done();
      return;
    }
    busy = true;
    card.classList.add(direction === "back" ? "flip-out-back" : "flip-out-next");
    window.setTimeout(function () {
      currentIndex = index;
      renderQuestion();
      // Paksa reflow supaya transisi kembali ke posisi awal jalan.
      void card.offsetWidth;
      card.classList.remove("flip-out-next", "flip-out-back");
      window.setTimeout(function () { busy = false; if (done) done(); }, 380);
    }, 200);
  }

  function moveTo(index, direction) {
    if (busy || submitted) return;
    flipTo(index, direction);
  }

  // ==========================================
  // TOMBOL BACK
  // ==========================================
  backBtn.addEventListener("click", function () {
    if (currentIndex > 0) moveTo(currentIndex - 1, "back");
  });

  // ==========================================
  // TOMBOL NEXT / LIHAT HASIL
  // ==========================================
  nextBtn.addEventListener("click", function () {
    if (busy || submitted) return;

    // Validasi jawaban
    if (answers[currentIndex] === undefined) {
      validationMessage.textContent =
        "Silakan pilih satu jawaban sebelum melanjutkan.";
      return;
    }

    // Jika belum pertanyaan terakhir
    if (currentIndex < questions.length - 1) {
      moveTo(currentIndex + 1, "next");
      return;
    }

    // ======================================
    // MENYIAPKAN DATA UNTUK BACKEND
    // (format sama seperti sebelumnya)
    // ======================================
    var payload = questions.map(function (q, index) {
      return {
        question_id: index + 1,
        criterion: q.criterion,
        alternative: q.alternative,
        score: Number(answers[index])
      };
    });

    hidden.value = JSON.stringify(payload);
    submitted = true;
    nextBtn.disabled = true;
    nextBtn.textContent = "Mengirim...";

    // Kirim form ke Flask (/submit-questionnaire).
    // Belum login -> diarahkan ke login; sesudah login
    // -> diarahkan ke dashboard.
    form.requestSubmit();
  });

  // ==========================================
  // TOMBOL CLOSE (ulangi dari awal)
  // ==========================================
  closeBtn.addEventListener("click", function () {
    if (busy || submitted) return;
    if (Object.keys(answers).length &&
        !window.confirm("Ulangi kuesioner dari awal? Jawaban saat ini akan dihapus.")) return;
    answers = {};
    flipTo(0, "back");
  });

  // ==========================================
  // JALANKAN KUIS
  // ==========================================
  renderQuestion();
})();
