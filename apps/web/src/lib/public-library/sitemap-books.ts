/** "all", or the books whose chapters are listed. Every open book's own page always is. */
type ChapterScope = "all" | ReadonlySet<string>;

/**
 * The books we made from scans of printed editions, less those whose text is already on
 * well-known sites. A new site listing 28,000 pages at once, many of them on such sites
 * already, can look like bulk copying, so these go first (Carter, 28 Dec 2026).
 *
 * This list only narrows: a book on it that is not open has no sitemap
 * (`openBooks` in source.ts is the rule).
 */
const FIRST_BATCH: ChapterScope = new Set([
  "0b3f419a-b829-531c-8950-7eb9ef78be24", // Basil: Concerning Faith
  "aa38c53c-b120-5c17-b014-a2b6aea191a9", // Basil: On the Judgment of God
  "14bcc4a5-2bbc-580e-86fd-fa8a1f2dfdda", // Basil: Preliminary Sketch of the Ascetic Life
  "6c4d5094-fa80-5d2b-baeb-1485c574b733", // Basil: The Longer Rules
  "d386f6e0-4a15-5829-b605-da40db234e9a", // Basil: The Morals
  "5348202d-4fb6-550c-8d7f-c0277b6578b4", // Basil: The Shorter Rules
  "fc6e9b7b-5e6c-5fbe-85f1-429256e2d0b9", // Ephrem the Syrian: Rhythms upon the Faith, against the Disputers
  "90988a5d-e95c-53ab-9b06-2373c3bb70ca", // Ephrem the Syrian: Select Metrical Homilies
  "a1ecaa7d-6a05-5228-aac5-6e145d5b1135", // Ephrem the Syrian: Select Metrical Hymns
  "ab5c1ca7-b78a-5bde-beea-c07d019b6a5b", // Ephrem the Syrian: Three Rhythms concerning the Faith
  "8a72708b-f1ef-5357-9ee5-6527670e3d42", // Gregory of Tours: The History of the Franks
  "61c78e9f-3edf-5205-98e8-d9a688349496", // Gregory the Great: Morals on the Book of Job
  "6a188562-8ddf-56e6-87af-d56faf5b0863", // John Chrysostom: Four Discourses, Chiefly on the Parable of the Rich Man and Lazarus
  "a1dc69c7-9088-530c-ba7d-90c56dd2c5c9", // Pseudo-Basil: Ascetic Discourses
  "66111561-a95b-519d-92c3-9d921bf56800", // Salvian of Marseilles: On the Government of God
  "9ca50111-b880-5ddd-b420-c59286799f32", // Sarapion of Thmuis: Bishop Sarapion's Prayer-Book
  "701e3fa3-c284-5e43-8efa-7fa86f2a461a", // Pope Leo XIII: Officiorum ac Munerum
  "706adce0-8af2-5a30-877b-82e701601a53", // Council of Basel-Ferrara-Florence
  "bfcce97d-adf8-5e3c-8b8f-7e7887a6b205", // Council of Constance
  "8548da71-b46a-5411-ac69-204ccf7322e0", // Council of Vienne
  "d9189059-da4c-5528-aea5-3ec35864c077", // Fifth Lateran Council
  "6eb88704-07df-52f6-b8bf-64f2e026c23a", // First Council of Lyons
  "37829660-f962-5b93-b9a7-c79b5d03f170", // First Lateran Council
  "ef2654f7-1d3f-5dd0-b69b-ce0cb8626a61", // Fourth Council of Constantinople
  "49b534a0-0692-5f8c-8ab7-9da0288e4de1", // Fourth Lateran Council
  "237081c4-64d8-52d2-a19e-66d6e5f01f1f", // Second Council of Lyons
  "6410138e-f599-5155-a615-fc79250cf608", // Second Lateran Council
  "51599a74-556f-577c-9828-88b5472baf2f", // Third Lateran Council
  "f4987a29-60eb-5834-9cf0-045324a8f1b0", // Pope Benedict XIV: Vix Pervenit
  "0331a922-e070-507b-a723-88e5a832f491", // Pope Clement XIV: Cum Summi
  "457a7c24-654c-5bc5-8133-7407874b8409", // Pope Clement XIV: Salutis Nostrae
  "4b3489b7-1fa4-530a-9d2b-af1513f6030d", // Pope Gregory XVI: In Supremo Apostolatus
  "2b203418-38ab-5ae0-982a-0ce7ef1af3fb", // Pope Gregory XVI: Inter Praecipuas
  "e6cdb4bb-5cdb-5506-82a0-4a9eaedaed7c", // Pope Gregory XVI: Singulari Nos
  "82e3ba38-e236-5d0b-bf1f-30a7a50b209f", // Pope Leo XII: Ubi Primum (1824)
  "d128f03e-1df3-5cd1-8268-d91cc5458043", // Pope Leo XIII: Amantissimae Voluntatis
  "b9e6baaa-2163-55c1-af1a-938b1ab0d175", // Pope Leo XIII: Au Milieu des Consolations
  "f7dd3ae6-6a13-5353-a0b4-894d26334ff3", // Pope Leo XIII: En Tout Temps
  "1a8ed7d0-3233-57b7-b11e-3aca3a6b470d", // Pope Leo XIII: Praeclara Gratulationis Publicae
  "4a040bcf-ecd2-5547-8373-32966b8b763c", // Pope Leo XIII: Vigesimo Quinto Anno
  "f6044ab3-e9a0-501c-b987-1831716e5da1", // Pope Leo XIII: Vigilantiae Studiique
  "9d7bcb10-5f20-5e83-a592-b237eed5b8e8", // Pope Martin V: Inter Cunctas
  "2f92bbcb-619d-5d04-b9e0-e8be423b2feb", // Pope Paul III: Sublimis Deus
  "115bdbfd-9de8-5d54-a970-7e3cafdeba63", // Pope Pius IX: Amantissimi Redemptoris
  "d6ecb3a9-6a32-568a-817d-53b1390a55f7", // Pope Pius IX: Apostolicae Nostrae Caritatis
  "49227f30-0b32-544c-adda-9180a888fc2b", // Pope Pius IX: Cum Sancta Mater Ecclesia
  "5cdd313f-f68e-5a9b-abfe-ca9b5660ae3d", // Pope Pius IX: Etsi Multa
  "25fb09e6-6c9b-56ce-b50b-e9dc03bc79a7", // Pope Pius IX: Exultavit Cor Nostrum
  "1916beac-f8f6-59fa-bfeb-0facfbb6052b", // Pope Pius IX: Graves Ac Diuturnae
  "3bcae73a-4e86-5cfb-9bf7-efc71fd6969d", // Pope Pius IX: Gravibus Ecclesiae
  "a9956e54-3212-501d-96b4-51c14137b8b1", // Pope Pius IX: Ineffabilis Deus
  "dddc9eb5-4c5a-55a2-9202-f93453fe900e", // Pope Pius IX: Inter Multiplices
  "13215d9a-cc71-5ef0-a2c0-cd6da3319691", // Pope Pius IX: Levate
  "a7d81ceb-501f-5b85-97ce-8c26e6168a45", // Pope Pius IX: Nostis Et Nobiscum
  "1c341d85-24a7-5603-8f72-8fb20d25292b", // Pope Pius IX: Nullis Certe Verbis
  "9ab89df1-f20a-55c8-ac34-b0fa53f39c40", // Pope Pius IX: Quanto Conficiamur Moerore
  "bb9956d5-402b-5829-bd42-77d02a763007", // Pope Pius IX: Qui Nuper
  "9cef439f-e906-5eb4-b096-ad30e27be3b7", // Pope Pius IX: Qui Pluribus
  "eee1a6b6-6e6c-5c84-8a31-e071b361efb3", // Pope Pius IX: Quod Nunquam
  "cc81769d-2c6a-5735-9562-a4cb600edb41", // Pope Pius IX: Respicientes
  "db3c5936-fd8e-5113-b60a-bd21373b3918", // Pope Pius IX: Ubi Primum (1849)
  "29897c86-0820-5f41-a3f6-951743a69566", // Pope Pius IX: Vix Dum A Nobis
  "bc50283d-09b3-542c-90ce-6154851c64be", // Pope Pius VII: Diu Satis
  "98729a24-d078-591f-9290-407b43ed0ee1", // Pope Pius VIII: Traditi Humilitati
  "f3196ac1-ae24-5da2-831b-207a9cd40b75", // Pope Pius X: Haerent Animo
  "83ef10a9-f7a6-594c-b29d-bf96bf9dccbd", // Pope Pius XII: Menti Nostrae
  "63dae19d-cc69-51b6-a665-b1328193eaf1", // Alphonsus Liguori: Dignity and Duties of the Priest; or, Selva
  "85219db8-a169-5380-a4f6-99eff942b311", // Alphonsus Liguori: Letters of St. Alphonsus, General Correspondence: Before the Episcopate
  "ae948290-d868-52d0-9f1c-346ea4fbb7f7", // Alphonsus Liguori: Letters of St. Alphonsus, General Correspondence: During the Episcopate
  "53d49446-7095-57d5-ad23-54edad1f2b1d", // Alphonsus Liguori: Letters of St. Alphonsus, General Correspondence: Last Years
  "3c82080a-9174-5c8b-a3bf-a29a9d4fbe76", // Alphonsus Liguori: Letters of St. Alphonsus, Special Correspondence: Scientific Letters, I
  "3b801d6c-fad2-5120-871d-5eaee40aeba4", // Alphonsus Liguori: Letters of St. Alphonsus, Special Correspondence: Scientific Letters, II, and Pastoral Letters
  "60a2e32b-bce3-5e86-80f9-7b9bfdd086a5", // Alphonsus Liguori: Miscellany
  "68a81abe-48ef-5a8c-a3d7-f7055b22ac7a", // Alphonsus Liguori: Preaching
  "c0783855-ac56-5118-80ac-e6253cb29e6e", // Alphonsus Liguori: Preparation for Death
  "0bafd4ef-20a8-5836-a9db-02a98a77fbe5", // Alphonsus Liguori: The Divine Office: Explanation of the Psalms and Canticles
  "d9b5cb58-c453-5627-89f8-f5c34799427e", // Alphonsus Liguori: The Great Means of Salvation and of Perfection
  "82c0c8c3-a2b8-5c1d-901c-86a87518b38b", // Alphonsus Liguori: The Holy Eucharist
  "fce79ac6-ee67-50f0-95fc-212019a7ab25", // Alphonsus Liguori: The Holy Mass
  "a15010a4-6b4d-5353-aecd-4cf5c6676e87", // Alphonsus Liguori: The Incarnation, Birth and Infancy of Jesus Christ
  "9d751546-86ea-5ac6-94d1-4765dcd92cb2", // Alphonsus Liguori: The Passion and the Death of Jesus Christ
  "7128bd15-6daa-550f-a7c8-dfafb445134b", // Alphonsus Liguori: The True Spouse of Jesus Christ
  "54a57b83-126f-5c69-8aa6-1863ff0c2e3f", // Alphonsus Liguori: The Way of Salvation and of Perfection
  "14696c6f-392f-5a51-8835-ce56383be026", // Alphonsus Liguori: Victories of the Martyrs
  "5e82052d-a521-5155-9e52-661c867bcbc2", // Antony Koch, adapted by Arthur Preuss: Moral Theology: Introduction and Morality
  "d0681f74-d4bc-5fc7-bfcc-3be8f498005b", // Antony Koch, adapted by Arthur Preuss: Moral Theology: Man's Duties to God
  "47cb1558-a337-5c12-ba78-3039b0546820", // Antony Koch, adapted by Arthur Preuss: Moral Theology: Man's Duties to Himself
  "4a9ad275-8da2-5471-97aa-b2fda17f7763", // Antony Koch, adapted by Arthur Preuss: Moral Theology: Man's Duties to His Fellowmen
  "786041b8-ecb5-528f-8313-d06688a54d93", // Antony Koch, adapted by Arthur Preuss: Moral Theology: Sin and the Means of Grace
  "ae8f8af2-d268-5888-84d4-b91870b6cf8a", // Bernard of Clairvaux: Concerning Grace and Free Will
  "4ce5c26d-9cf1-5833-8c35-2994def67b89", // Bernard of Clairvaux: On Consideration
  "c1c4a2d5-e093-51c6-9e04-c1f01f02bc78", // Bernard of Clairvaux: Sermons on the Canticle of Canticles
  "904e6cf6-8d43-5007-9f7f-1ccc9d487104", // Bonaventure: The Life of Saint Francis
  "287c31de-a53a-5d05-9439-4c7abb8e6bed", // Columba Marmion: Christ in His Mysteries
  "48de234e-c7e6-5ae5-b8e5-2dd548f972da", // Columba Marmion: Christ the Life of the Soul
  "4eed3d71-2e49-5a19-ab0b-2442a19fc368", // Elizabeth of the Trinity: The Praise of Glory
  "4c53f2e6-cb18-5922-a96e-41b5b30b84d1", // Francis de Sales: Letters to Persons in Religion
  "790e07ca-cf31-5507-8d5e-2b3dcb8ae10a", // Francis de Sales: The Catholic Controversy
  "43f97e9a-4002-51a9-ac6c-740be8eaf6a2", // Frederick William Faber: All for Jesus
  "9c2ad2a0-0e2a-53d9-8065-d50cc4eb9541", // Frederick William Faber: Growth in Holiness
  "7611a9c7-9a66-5212-8067-e399f48234b1", // Gertrude the Great: The Exercises of Saint Gertrude
  "1e5c8eb4-5cbd-56cb-8df0-c1038f9d4690", // Gertrude the Great: The Life and Revelations of Saint Gertrude
  "73944058-a5dc-5b71-9fab-08b58ec75140", // Johann Adam Möhler: Symbolism
  "1fcafd03-1b27-5956-9f55-8e07c6e85930", // John Fisher: Commentary on the Seven Penitential Psalms
  "2e3819fa-9a6f-54b5-8a61-7070016bf667", // John Vianney: Thoughts of the Curé of Ars
  "828712a3-c518-5ac0-9cb8-7e2e11e88508", // John of Avila: Letters of Blessed John of Avila
  "a399e1c3-2b63-5bdb-a711-536ec5318f21", // Joseph Pohle, adapted by Arthur Preuss: Christology
  "63846728-be2b-533d-9dd8-70251cbe21a2", // Joseph Pohle, adapted by Arthur Preuss: Eschatology
  "9a27559c-f03a-55e9-b483-e755273ae75e", // Joseph Pohle, adapted by Arthur Preuss: God
  "b0f117c0-2938-5bbd-902e-2920b2f3647d", // Joseph Pohle, adapted by Arthur Preuss: God, the Author of Nature and the Supernatural
  "bf78a3b8-5381-5ad6-b64a-f4331dd8077d", // Joseph Pohle, adapted by Arthur Preuss: Grace, Actual and Habitual
  "7604c0e5-a364-53d4-bfe4-ff73f81e1774", // Joseph Pohle, adapted by Arthur Preuss: Mariology
  "e4234764-0a5c-5f4a-a572-6138b0d4886a", // Joseph Pohle, adapted by Arthur Preuss: Soteriology
  "32aec1c2-37a6-55a1-8a66-9b6c50cde27f", // Joseph Pohle, adapted by Arthur Preuss: The Divine Trinity
  "b008fe22-98b5-5f5a-816f-d1a9d7816758", // Joseph Pohle, adapted by Arthur Preuss: The Sacraments: Extreme Unction, Holy Orders, Matrimony
  "8d350531-70ce-5bb1-969f-2eba8e7b4c49", // Joseph Pohle, adapted by Arthur Preuss: The Sacraments: In General, Baptism, Confirmation
  "63bc70f9-34cc-5503-98de-14bd8c680e42", // Joseph Pohle, adapted by Arthur Preuss: The Sacraments: Penance
  "a0236220-c065-5265-b79c-4501b23fa393", // Joseph Pohle, adapted by Arthur Preuss: The Sacraments: The Holy Eucharist
  "2d1b9bf3-980c-5b45-9395-0dff75abba75", // Juan de Bonilla: The Peace of the Soul
  "a6967cdf-010e-5cfb-9c3f-65b4a27de4eb", // Louis Lallemant: The Spiritual Doctrine of Father Louis Lallemant
  "7ce7ed34-9573-5b67-aacf-6ff6ec5f3c0c", // Matthias Joseph Scheeben, after Juan Eusebio Nieremberg: The Glories of Divine Grace
  "2d5b7529-6528-5900-a874-672ed0490c83", // Robert Bellarmine: The Art of Dying Well
  "cdf55667-33d2-52c3-8e4c-63cabb47ce2b", // Robert Bellarmine: The Eternal Happiness of the Saints
  "014876e8-9a92-514d-bdc4-2ee4a2a009f3", // Teresa of Avila: The Letters of Saint Teresa
  "5082bdb8-2b8a-5313-a408-d88feb3d69e4", // William of St Thierry: The Golden Epistle
]);

/** To list every open book's chapters, change FIRST_BATCH here to "all". */
export const CHAPTERS_IN_SITEMAP: ChapterScope = FIRST_BATCH;
