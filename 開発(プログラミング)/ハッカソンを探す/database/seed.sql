INSERT INTO Taikai (
    title, hizuke, zikann, demoday, syou, taikai_ruuru, gaiyou
)
SELECT
    'サンプル：地域課題解決ハッカソン',
    '2026-12-20',
    '10:00',
    '2026-12-22',
    '最優秀賞：賞金5万円',
    'チームで参加し、開催期間内に成果物を提出してください。',
    '地域の課題をテクノロジーで解決するアイデアを募集します。'
WHERE NOT EXISTS (
    SELECT 1 FROM Taikai WHERE title = 'サンプル：地域課題解決ハッカソン'
);

INSERT INTO hackathon_prizes (
    taikai_id, title, prize_type, amount, reward_detail, winner_count, display_order
)
SELECT
    taikai.id, '最優秀賞', 'cash', 50000, '賞金5万円', 1, 1
FROM Taikai AS taikai
WHERE taikai.title = 'サンプル：地域課題解決ハッカソン'
  AND NOT EXISTS (
      SELECT 1
      FROM hackathon_prizes AS prize
      WHERE prize.taikai_id = taikai.id AND prize.title = '最優秀賞'
  );

INSERT INTO Taikaikizon (
    title, external_url, hizuke, zikann, demoday, syou, taikai_ruuru, gaiyou
)
SELECT
    'サンプル：オープンデータ活用ハッカソン',
    'https://example.com/hackathon',
    '2027-01-15',
    '09:30',
    '2027-01-16',
    '賞品あり',
    '参加条件は公式ページを確認してください。',
    'オープンデータを活用したサービスを開発するイベントです。'
WHERE NOT EXISTS (
    SELECT 1 FROM Taikaikizon WHERE title = 'サンプル：オープンデータ活用ハッカソン'
);
