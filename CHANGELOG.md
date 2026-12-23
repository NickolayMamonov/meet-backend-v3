# Changelog

## [1.7.2](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.7.1...v1.7.2) (2026-12-23)


### Fixes

* add bounded stopped v3 LocationIQ OFF recovery ([#175](https://github.com/NickolayMamonov/meet-backend-v3/issues/175)) ([5fdf98d](https://github.com/NickolayMamonov/meet-backend-v3/commit/5fdf98d0984a75e373d3508d6d8904d4d419ed97))
* allow explicit ordinary deploy from stopped backend ([c32c15d](https://github.com/NickolayMamonov/meet-backend-v3/commit/c32c15d1a8a4781b0bb74321cb1cd5dd1ab7f7f7))
* allow explicit ordinary deploy from stopped backend ([268bb48](https://github.com/NickolayMamonov/meet-backend-v3/commit/268bb48f3ec2df52741ec790d8b08527d54bc824))
* hash resolved LocationIQ compose model ([#174](https://github.com/NickolayMamonov/meet-backend-v3/issues/174)) ([97f1c14](https://github.com/NickolayMamonov/meet-backend-v3/commit/97f1c14054c7ec37863f1f06e906b194dfc58336))
* require expected tooling sha for LocationIQ enable ([#173](https://github.com/NickolayMamonov/meet-backend-v3/issues/173)) ([bfd3e08](https://github.com/NickolayMamonov/meet-backend-v3/commit/bfd3e083f3ddc1e06677841adc8cab32f8de59cd))
* stabilize stopped backend mount inspection order ([e760e36](https://github.com/NickolayMamonov/meet-backend-v3/commit/e760e3686129c1ce61217d1619c19511b8d419c9))
* **timepad:** match real venue address forms and bound selection ([06d10db](https://github.com/NickolayMamonov/meet-backend-v3/commit/06d10db05aa22367ac5a96fb3fd0758730e92e9d))
* validate declared legacy bind mount representations ([9c405cf](https://github.com/NickolayMamonov/meet-backend-v3/commit/9c405cf6a184c2470e362b90676d3f1128e1c959))
* validate public Docker recovery state ([#176](https://github.com/NickolayMamonov/meet-backend-v3/issues/176)) ([8184b18](https://github.com/NickolayMamonov/meet-backend-v3/commit/8184b186a55975613ae2eeebb24c5968c0dec688))
* verify effective stopped backend settings on Compose hash drift ([1d0d593](https://github.com/NickolayMamonov/meet-backend-v3/commit/1d0d593ab61b9e8dfa57153e8a064314a84ee31f))

## [1.7.1](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.7.0...v1.7.1) (2026-11-28)


### Fixes

* **release:** retire v1.7.0 recovery restrictions ([bf134e2](https://github.com/NickolayMamonov/meet-backend-v3/commit/bf134e2a8d6bd31723baa7b7b9750602071d2988))
* **release:** retire v1.7.0 recovery restrictions ([9152042](https://github.com/NickolayMamonov/meet-backend-v3/commit/91520425f4172d98c52fdf2b9192a3cc7e237a50))
* **test-vps:** validate ordinary candidate start time ([0ca9f61](https://github.com/NickolayMamonov/meet-backend-v3/commit/0ca9f61c6402b489487bf348a1fc59d6153c7643))
* **timepad:** bound saved event refresh dates ([c08f68f](https://github.com/NickolayMamonov/meet-backend-v3/commit/c08f68f6edd427b91f0685eca9791a6a910814dc))

## [1.7.0](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.6.0...v1.7.0) (2026-11-03)


### Features

* **timepad:** admit eligible online events ([b2e83d4](https://github.com/NickolayMamonov/meet-backend-v3/commit/b2e83d4900f1ddf2a9f17158aa984e0de105c9c4))


### Fixes

* accept proof-bound transaction pointer after prepare ([b795b2f](https://github.com/NickolayMamonov/meet-backend-v3/commit/b795b2f1e1fbcd25345738a7ca97628dbf250fd7))
* admit validated foreign recovery state without mutation ([a58a09a](https://github.com/NickolayMamonov/meet-backend-v3/commit/a58a09a251e4c84f748b95ce1e03f49e6e9683b4))
* authenticate recovery inputs and admit terminal metadata safely ([c052430](https://github.com/NickolayMamonov/meet-backend-v3/commit/c0524302ac38f32a24b90d7d0d2d240ef0e99119))
* bind delivery-OFF inspections to local Docker daemon ([24abf5c](https://github.com/NickolayMamonov/meet-backend-v3/commit/24abf5cc672b21521e0744b32ad4ec08d415b13f))
* bind selected platform proof to opaque Docker image identity ([6926e98](https://github.com/NickolayMamonov/meet-backend-v3/commit/6926e9847abac275577ff38b72a1b309c7abc0d6))
* bound first v1.6.0 pending LocationIQ OFF transition ([466a9e7](https://github.com/NickolayMamonov/meet-backend-v3/commit/466a9e74a5bdabf606d0e0e283cffbf5f664d04e))
* bound first v1.6.0 pending LocationIQ OFF transition ([addf74a](https://github.com/NickolayMamonov/meet-backend-v3/commit/addf74af9452d8e910fda030bf297c11f45479a3))
* bound recovery inventory descriptors and retain authenticated oracle ([559cc58](https://github.com/NickolayMamonov/meet-backend-v3/commit/559cc5807afcf09c49f9969688f57e4971dc5fe4))
* **deploy:** attribute reachable native adoption failures ([5213c4f](https://github.com/NickolayMamonov/meet-backend-v3/commit/5213c4f5ad0ae7a815ed9b9b52112a2812ae0145))
* **deploy:** attribute reachable native adoption failures ([58dce47](https://github.com/NickolayMamonov/meet-backend-v3/commit/58dce47cf89b7332612cb7ebdbd66af6a9a71583))
* **deploy:** attribute selected native adoption rejections ([c251bc6](https://github.com/NickolayMamonov/meet-backend-v3/commit/c251bc6b7bc9650fd58bce422ba14393b9f61f72))
* **deploy:** attribute selected native adoption rejections ([7c9b383](https://github.com/NickolayMamonov/meet-backend-v3/commit/7c9b383c07f6edce0bce3c38262f74fc62d56b1c))
* **deploy:** keep root fallback outside recovery admission ([a53f073](https://github.com/NickolayMamonov/meet-backend-v3/commit/a53f0736baac4a8ff7f1324d82bbeea98f45095d))
* **deploy:** pin exact observed predecessor image identity ([7b26640](https://github.com/NickolayMamonov/meet-backend-v3/commit/7b26640fe16e90307d8f17f9d97c56ce55435792))
* **deploy:** pin exact observed predecessor image identity ([0fd9de0](https://github.com/NickolayMamonov/meet-backend-v3/commit/0fd9de019cb78f6d67220bb6a8d3e5f742a1080e))
* **deploy:** reconcile exact failed v1.6.0 deployment forward ([dd1d558](https://github.com/NickolayMamonov/meet-backend-v3/commit/dd1d558d2e2cb2a21d91a2beacabfcf9de209cfb))
* **deploy:** reconcile exact failed v1.6.0 deployment forward ([a9a948e](https://github.com/NickolayMamonov/meet-backend-v3/commit/a9a948e368b1e6dab06db4d029e183f77fd59f1b))
* normalize staged deployment tooling ownership ([34f3b8a](https://github.com/NickolayMamonov/meet-backend-v3/commit/34f3b8a72c20872ec36fb93b6a0e4bb42b090621))
* normalize staged deployment tooling ownership ([0190f00](https://github.com/NickolayMamonov/meet-backend-v3/commit/0190f00f64624e0ace26f81ae36a5ca8b570685f))
* pin delivery-off inspections to controlled local Docker daemon ([a87acb9](https://github.com/NickolayMamonov/meet-backend-v3/commit/a87acb9a31add5b54cae4b51912a80a0fafa3e7f))
* preserve native producer validation and complete admission evidence ([749ebeb](https://github.com/NickolayMamonov/meet-backend-v3/commit/749ebeb0a107a46750688cfb2129f8503a62eb88))
* preserve selected-platform proof across SSH evidence transport ([a713bf7](https://github.com/NickolayMamonov/meet-backend-v3/commit/a713bf7d61021149a9968c0ef71652e4543b19d5))
* recheck pending witness immediately before cleanup finalization ([8efb282](https://github.com/NickolayMamonov/meet-backend-v3/commit/8efb282607f4677b1139fb4c4b59a698ba397133))
* **recovery:** authenticate historical original compose witness ([f04cecd](https://github.com/NickolayMamonov/meet-backend-v3/commit/f04cecdd4a9f8f716174b87ec3be0e03b6a5e190))
* **recovery:** clean runtime probe allocations ([75fd5d3](https://github.com/NickolayMamonov/meet-backend-v3/commit/75fd5d3c4a8a60b1a062c631e21784d29e6cac48))
* retain pending-file witness during predecessor cleanup ([1a3e16a](https://github.com/NickolayMamonov/meet-backend-v3/commit/1a3e16aca01190e539f2bcfa28853d78711b4beb))
* retain strict defaults for extracted legacy preflight callers ([503b6b5](https://github.com/NickolayMamonov/meet-backend-v3/commit/503b6b592123cf013e2e0ae8f78291de6d7ca80e))
* **test-vps:** forward explicit up verb through provider compose helper ([a763499](https://github.com/NickolayMamonov/meet-backend-v3/commit/a763499684e20656c1b3dea29f665c479a36d319))
* **test-vps:** preserve explicit Compose up routing ([6431708](https://github.com/NickolayMamonov/meet-backend-v3/commit/64317088ae3de2ef12f67303e153bd1566ffefb3))

## [1.6.0](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.5.1...v1.6.0) (2026-10-26)


### Features

* add exact-image protected LocationIQ enable operation ([0bf1da7](https://github.com/NickolayMamonov/meet-backend-v3/commit/0bf1da7f53fc91c8b669deef662a0b5e24901350))
* add protected LocationIQ delivery with explicit geocoder off ([5f50c0c](https://github.com/NickolayMamonov/meet-backend-v3/commit/5f50c0c6cb71f53e842a4c5a46730782e547e0fd))
* add protected LocationIQ key delivery with geocoding held off ([16eca40](https://github.com/NickolayMamonov/meet-backend-v3/commit/16eca405ac4f5d5b7137ae353f4625568513ac05))
* **ingestion:** prepare bounded Timepad venue enrichment before catalog apply ([04cdf4f](https://github.com/NickolayMamonov/meet-backend-v3/commit/04cdf4fecb11a13ea786bbaf1f67c6b332b15827))
* **ops:** prepare bounded LocationIQ fixture diagnostic mode ([4c7465a](https://github.com/NickolayMamonov/meet-backend-v3/commit/4c7465a75addcfd09240ec5fc2c84f576b9ab760))
* **ops:** prepare source-only bounded LocationIQ diagnostic ([2d18095](https://github.com/NickolayMamonov/meet-backend-v3/commit/2d18095a4a8677f2842587abda099f410d14045c))


### Fixes

* **ingestion:** validate parsed geocoder authority before transport ([436bbc7](https://github.com/NickolayMamonov/meet-backend-v3/commit/436bbc76c8fb4592cde55b4f35ab8452c37186d7))
* pin enable-only Docker commands to local daemon ([6016f64](https://github.com/NickolayMamonov/meet-backend-v3/commit/6016f64ccfe72a307fd535709110120aee419ecf))
* reject alternate geocoder enable configuration channels ([1d199b8](https://github.com/NickolayMamonov/meet-backend-v3/commit/1d199b8bd4be95196ed42fb8fa24a66c7e576dba))
* **release:** admit exact empty v1.5.1 continuation ([21175d3](https://github.com/NickolayMamonov/meet-backend-v3/commit/21175d3ff2029b6adfc8eddc17a1a4e20ea92b92))
* **release:** admit exact empty v1.5.1 continuation ([9f1c2fe](https://github.com/NickolayMamonov/meet-backend-v3/commit/9f1c2fef05d1465ae446a61e7b64aa44d3e4903f))
* safely enrich Timepad coordinates before catalog transactions ([516aa3e](https://github.com/NickolayMamonov/meet-backend-v3/commit/516aa3ed8a110fc4fe1dfbd26bdc1efecf5d2644))
* **test:** prevent privileged diagnostic harness bytecode writes ([c19fbc1](https://github.com/NickolayMamonov/meet-backend-v3/commit/c19fbc1b834449043a70d539a61040cead623f46))

## [1.5.1](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.5.0...v1.5.1) (2026-10-23)


### Fixes

* accept existing secure empty deployment lock for token setup ([317f819](https://github.com/NickolayMamonov/meet-backend-v3/commit/317f81925d331a360a6b27317c0c01822dd9fe68))
* add manual protected Timepad token configuration ([828e2e5](https://github.com/NickolayMamonov/meet-backend-v3/commit/828e2e5a8c4afc73c408d7b81c05cfbd2a2c9ee4))
* bound Timepad discovery to adult professional IT in Moscow ([f9be1b2](https://github.com/NickolayMamonov/meet-backend-v3/commit/f9be1b2531db2d35e64b7e315ed2e1eafa281582))
* configure Timepad token through a protected manual workflow ([dbd5880](https://github.com/NickolayMamonov/meet-backend-v3/commit/dbd5880d6ba889e7a3981ee0fad2d1b40574ee63))
* conservatively classify ambiguous child audience wording ([8cdc45a](https://github.com/NickolayMamonov/meet-backend-v3/commit/8cdc45adf1399104ceb94795f2eccaed44ea092f))
* cover explicit child and school student audiences ([72b826a](https://github.com/NickolayMamonov/meet-backend-v3/commit/72b826a7c76c3cdfd205d06d52a36df60cce6abc))
* cover singular and plural child audience nouns ([4f4c01d](https://github.com/NickolayMamonov/meet-backend-v3/commit/4f4c01dab6bdfa6a04adc1681f8a94760a02e911))
* **deploy:** define predecessor cleanup before signal dispatch ([5eca323](https://github.com/NickolayMamonov/meet-backend-v3/commit/5eca3237cf02ce9f99fca5f17186c4327d3244c7))
* **deploy:** define transaction marker writer before coordinator startup ([cbf0df5](https://github.com/NickolayMamonov/meet-backend-v3/commit/cbf0df58ce99a017fbd0f48b7cfac1020fa17939))
* **deploy:** initialize provider transaction marker writer before first call ([e736b0b](https://github.com/NickolayMamonov/meet-backend-v3/commit/e736b0b648a54945a759f7ced5d4bd5ff4657f31))
* **deploy:** preserve invariant arguments and disabled-provider evidence ([fbd61f7](https://github.com/NickolayMamonov/meet-backend-v3/commit/fbd61f786ba84464332b6592c7e8bd52b0a548b8))
* **deploy:** unblock bounded invariant checks and false provider evidence ([a67b12a](https://github.com/NickolayMamonov/meet-backend-v3/commit/a67b12ae6ef35bbcd9895467a9e9f1725143ade7))
* distinguish child audience from technical child processes ([e11d8d2](https://github.com/NickolayMamonov/meet-backend-v3/commit/e11d8d2b9f076a2015053e2402c1b7392de0e92b))
* distinguish empty deployment lock from private token environment ([16970df](https://github.com/NickolayMamonov/meet-backend-v3/commit/16970dffcb47547599a74764e64a3a8e776f83f4))
* distinguish explicit child ages and technical process context ([c0cc86e](https://github.com/NickolayMamonov/meet-backend-v3/commit/c0cc86e04cdf4650899bba67bf1a4ff2915a72e3))
* handle child possessives and mixed-age audience ranges ([ed6e35a](https://github.com/NickolayMamonov/meet-backend-v3/commit/ed6e35a53ec34fe121036993fcc535de8948b43c))
* recognize possessive child activity and toddler audience phrases ([59294f2](https://github.com/NickolayMamonov/meet-backend-v3/commit/59294f237dfffeee85add8b8a12e2b0a3c75d860))
* reject explicit English school student audiences ([09f5d3a](https://github.com/NickolayMamonov/meet-backend-v3/commit/09f5d3aa330c7f75c584bcec4067b99bcbabea5d))
* reject inflected school and child audience indicators ([385d593](https://github.com/NickolayMamonov/meet-backend-v3/commit/385d593f43f08a60dfc7913ba2abeae2b5334079))
* retain technical React children topics ([ebc5d29](https://github.com/NickolayMamonov/meet-backend-v3/commit/ebc5d29edafeba7899b284fc1b741d93adab6311))
* scope Timepad discovery to Moscow professional IT ([2bb3e89](https://github.com/NickolayMamonov/meet-backend-v3/commit/2bb3e8987d3ce8887a1f0c3ff75e6e6d2816c295))
* validate root staging and bind Timepad runtime gate to container identity ([52daf0b](https://github.com/NickolayMamonov/meet-backend-v3/commit/52daf0b8505fa43bc330e0d01e1f116ac1fe644a))

## [1.5.0](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.4.0...v1.5.0) (2026-10-21)


### Features

* enable governed automatic Timepad catalog ([37ee842](https://github.com/NickolayMamonov/meet-backend-v3/commit/37ee842a9260f6bcbcf830037bb9fd3d36f8d7f7))


### Fixes

* canonicalize protected descriptors ([0dab272](https://github.com/NickolayMamonov/meet-backend-v3/commit/0dab272cb5da84b919f0af6e52bfe4df02367007))
* close retention witness descriptors on failure ([1982ece](https://github.com/NickolayMamonov/meet-backend-v3/commit/1982ece0bf9a41ac794223e5b976c858488a095b))
* close witness descriptors on early failures ([7a48481](https://github.com/NickolayMamonov/meet-backend-v3/commit/7a484811f73518d07728cbf37f51f584a0c56893))
* keep jq descriptor helper portable ([afa1cc1](https://github.com/NickolayMamonov/meet-backend-v3/commit/afa1cc190b8be7c37c08c3579b39b806c6de5827))
* preserve Timepad state on apply failures ([e8f7372](https://github.com/NickolayMamonov/meet-backend-v3/commit/e8f7372422d274074f06ee5036d9d46a3b82c3c2))
* reject unbound artifact manifests ([0584d49](https://github.com/NickolayMamonov/meet-backend-v3/commit/0584d49842288bdebabdec0c5d06475c8f4efd06))
* retain witness descriptor ownership on failure ([72f652f](https://github.com/NickolayMamonov/meet-backend-v3/commit/72f652f0c06f080629a5deaf769eb3bb71694510))
* select admitted ORAS layout root ([bf44261](https://github.com/NickolayMamonov/meet-backend-v3/commit/bf44261ba7237a0a7c218e7effca1bd3d8bdb07f))

## [1.4.0](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.3.0...v1.4.0) (2026-09-17)


### Features

* **promotion:** admit populated beta state ([cb730ea](https://github.com/NickolayMamonov/meet-backend-v3/commit/cb730ea062454a0453010ff4eddeb5f6ccf51171))
* **promotion:** admit populated beta state ([1353a4d](https://github.com/NickolayMamonov/meet-backend-v3/commit/1353a4df4f3ab2d790b7de1e87c82e6eae268274))
* prove beta backup restore ([47ab2ef](https://github.com/NickolayMamonov/meet-backend-v3/commit/47ab2efbe26dfb2e77040e2b7ff605a174219a4d))
* prove beta backup restore ([66f2882](https://github.com/NickolayMamonov/meet-backend-v3/commit/66f2882fbaf076a9ad9d1fdc854b5bff6c772eb0))
* **push:** implement beta push reminders ([ad1dbf4](https://github.com/NickolayMamonov/meet-backend-v3/commit/ad1dbf470c40db7bb7f8b477560a7aa647dcd737))
* **push:** implement beta reminders ([d5a3680](https://github.com/NickolayMamonov/meet-backend-v3/commit/d5a368045fca28ad8c24b79705e462a5589163b1))


### Fixes

* bind API attestation transport ([8c3e6bd](https://github.com/NickolayMamonov/meet-backend-v3/commit/8c3e6bdb93b1b91aa0c8d23c928d4cae5d08fb6a))
* bind protected promotion authority to catalog ([509a184](https://github.com/NickolayMamonov/meet-backend-v3/commit/509a184b9fe9cf417cd04bf6a08b59bd89dbcfff))
* bind restore capacity and authority contracts ([1df09d0](https://github.com/NickolayMamonov/meet-backend-v3/commit/1df09d0e8787bf68d29b29595c704fdac7925a03))
* bind Sigstore predicate metadata ([3ba1233](https://github.com/NickolayMamonov/meet-backend-v3/commit/3ba1233d3f6e5e79f9cb27b21c8d85e2888153b5))
* bind tagless Sigstore artifact subjects ([767e93b](https://github.com/NickolayMamonov/meet-backend-v3/commit/767e93b299bda87d964139d0d52ebbd23613b1bc))
* close beta recovery rework blockers ([f7dd646](https://github.com/NickolayMamonov/meet-backend-v3/commit/f7dd646f0b2813ad1cd2a7a67fa4519d3c0abb3d))
* close beta recovery rework blockers ([b763d01](https://github.com/NickolayMamonov/meet-backend-v3/commit/b763d01dc13044bb33e145f7b27797de986a9b25))
* close beta recovery rework gaps ([64dbbd1](https://github.com/NickolayMamonov/meet-backend-v3/commit/64dbbd16995a89f2baf245f8b567b955d656a855))
* close beta recovery rework gaps ([589190d](https://github.com/NickolayMamonov/meet-backend-v3/commit/589190d44be03fd81e2a5ecb4d7fa598523dbe99))
* close beta recovery security gaps ([950a35b](https://github.com/NickolayMamonov/meet-backend-v3/commit/950a35b30d3fe1c61f59c900acdacd853f7af380))
* close recovery journal and residue gaps ([a40f26a](https://github.com/NickolayMamonov/meet-backend-v3/commit/a40f26a8eb13743847bc7c83299f477edc1c9264))
* close release publication races ([65b4f4f](https://github.com/NickolayMamonov/meet-backend-v3/commit/65b4f4f31623cf126544663e9800fa8fb7a57ac0))
* enforce v1.2.0 promotion floor ([d9bfbf6](https://github.com/NickolayMamonov/meet-backend-v3/commit/d9bfbf6f6888318a2b0546c2ee3ce268793a404b))
* gate recovery evidence on final cleanup ([17e7cf1](https://github.com/NickolayMamonov/meet-backend-v3/commit/17e7cf1921a84557fb10e6a31c8f4451472268d3))
* harden beta backup restore proof ([8fd02e3](https://github.com/NickolayMamonov/meet-backend-v3/commit/8fd02e399ba1762f4b148551d39d83c63fc8074e))
* harden v1.3.0 release recovery ([af499d1](https://github.com/NickolayMamonov/meet-backend-v3/commit/af499d160718dcd285c9e419e21da6066ea0afc6))
* normalize historical bundle hashes ([50d8139](https://github.com/NickolayMamonov/meet-backend-v3/commit/50d81390aa5d244b8660bf3756607f1b24202e13))
* preserve promotion expression whitespace accounting ([bbf2e90](https://github.com/NickolayMamonov/meet-backend-v3/commit/bbf2e90c1f05a8f90a5a7686247e194031067236))
* **promotion:** bind populated meeting admission ([bc4e312](https://github.com/NickolayMamonov/meet-backend-v3/commit/bc4e3123ae0268a08dcca9b0d37da94d9bcafd0d))
* **promotion:** close rework admission contracts ([6955903](https://github.com/NickolayMamonov/meet-backend-v3/commit/69559037e0b53e7ad4211e402b3a8f6beca678c9))
* **promotion:** complete populated admission proof ([4425b72](https://github.com/NickolayMamonov/meet-backend-v3/commit/4425b726000425091ca2908eb9cd2945815120fa))
* **promotion:** preserve probe fixture executable bit ([a717129](https://github.com/NickolayMamonov/meet-backend-v3/commit/a7171291988ea1ed4c8a67a4b9de50d3502dc784))
* **promotion:** repair rollback admission evidence ([37ebf5e](https://github.com/NickolayMamonov/meet-backend-v3/commit/37ebf5e62da610dbbe68f256f84f13a2de7486ed))
* **push:** apply recovery precedence and state constraints ([fd0ab82](https://github.com/NickolayMamonov/meet-backend-v3/commit/fd0ab82721923ca3c8cf0b3c8689362c25b7b7f5))
* **push:** close exact-head review gaps ([3fd279a](https://github.com/NickolayMamonov/meet-backend-v3/commit/3fd279a7761fc9d51b2579b4f9393c9122f335ba))
* **push:** close review blockers ([a604cef](https://github.com/NickolayMamonov/meet-backend-v3/commit/a604ceffa6be8c0e79b3b59cb0580bf48108b5e1))
* **push:** discover within reminder grace window ([241b3fe](https://github.com/NickolayMamonov/meet-backend-v3/commit/241b3fe0dfe48c9cdfd99e803d4d45acb90d8492))
* **push:** enforce dedicated Firebase project ([3717119](https://github.com/NickolayMamonov/meet-backend-v3/commit/371711972da6cf46e5c5383b0f53ff9111a34522))
* **push:** enforce diagnostic and target state contracts ([500a6c6](https://github.com/NickolayMamonov/meet-backend-v3/commit/500a6c65dd4fdbc443c8cdb27337e60006a53614))
* **push:** fence invalidation behind lease CAS ([22cae51](https://github.com/NickolayMamonov/meet-backend-v3/commit/22cae519f9011db27cfc34ab248ba1af075d499e))
* **push:** index installation owners across lifecycle ([26466e8](https://github.com/NickolayMamonov/meet-backend-v3/commit/26466e8edd4942d34a10ccd0ad210b7eacb7b3dd))
* **push:** index installation owners in V10 ([cbcad3b](https://github.com/NickolayMamonov/meet-backend-v3/commit/cbcad3b32531f00f8ffad902673168918401ccaf))
* **push:** keep reminder schema in authorized V10 ([25bdeac](https://github.com/NickolayMamonov/meet-backend-v3/commit/25bdeac5f029986f634e9afeaf42c31abc393e1e))
* **push:** preserve retry state at delivery boundary ([d24d1ab](https://github.com/NickolayMamonov/meet-backend-v3/commit/d24d1abcc960a3f309d97e649ff1186882a7e00a))
* **push:** recover overdue and fence stale leases ([96dce98](https://github.com/NickolayMamonov/meet-backend-v3/commit/96dce98633da5619591bef9bef30567ad3831a4b))
* **push:** serialize membership mutations ([055cfc9](https://github.com/NickolayMamonov/meet-backend-v3/commit/055cfc93a1b9b3863639cb52b34d68521221da30))
* recover exact v1.3.0 release draft ([79263bf](https://github.com/NickolayMamonov/meet-backend-v3/commit/79263bfed6427dc1a45900e338805c52dbd5f59d))
* recover exact v1.3.0 release draft ([25adf8f](https://github.com/NickolayMamonov/meet-backend-v3/commit/25adf8f0d481ede59fa30d1a03f67168a4c8f9cb))
* **recovery:** close cleanup admission race ([7185e3b](https://github.com/NickolayMamonov/meet-backend-v3/commit/7185e3bf74f17a0ebbdbc8fd63317389e28c8b85))
* reject malformed release asset IDs ([893f156](https://github.com/NickolayMamonov/meet-backend-v3/commit/893f156c75f1f9447538400080dff3fcf5325cf7))
* rework beta recovery proof gates ([c5fa114](https://github.com/NickolayMamonov/meet-backend-v3/commit/c5fa1140dd8cc14dc2e03b06a0422c25e3017e7d))
* satisfy shellcheck for recovery authorization ([8a3e17d](https://github.com/NickolayMamonov/meet-backend-v3/commit/8a3e17d0ecfd4d901cc1e276a8b94028495a252b))
* split historical promotion authorities ([32acb47](https://github.com/NickolayMamonov/meet-backend-v3/commit/32acb477804e1922980534a3af569be681dee49a))
* tolerate artifact retention rounding ([bbaec8b](https://github.com/NickolayMamonov/meet-backend-v3/commit/bbaec8b7ae60794cf1e0ebfa2ec2a5f1db3f5dbc))
* tolerate artifact retention rounding ([f29ceec](https://github.com/NickolayMamonov/meet-backend-v3/commit/f29ceec9a7e17539c80169ebe185d501dd246146))

## [1.3.0](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.2.0...v1.3.0) (2026-08-23)


### Features

* add exact dev test VPS promotion path ([cc4d840](https://github.com/NickolayMamonov/meet-backend-v3/commit/cc4d840cb0248e66666f98674ce035b66de04d3d))
* **deploy:** add durable Yandex SMTP rollout ([4680658](https://github.com/NickolayMamonov/meet-backend-v3/commit/46806584aceb86423b044463b1a096af9d9ddd93))
* **deploy:** add guarded test VPS promotion ([c8fc32b](https://github.com/NickolayMamonov/meet-backend-v3/commit/c8fc32bf627857123c34c5c198983078bfea344c))
* **deploy:** add guarded test VPS promotion ([9a89692](https://github.com/NickolayMamonov/meet-backend-v3/commit/9a89692bf12099734f2106ca6b4402e400f6bb9a))


### Fixes

* bind promotion evidence to predecessor proofs ([e30fe72](https://github.com/NickolayMamonov/meet-backend-v3/commit/e30fe72fbab3582d8d6f167fa2b9e74f6b8b8bf2))
* centralize dev promotion authorization ([adbae1f](https://github.com/NickolayMamonov/meet-backend-v3/commit/adbae1f36207317c21ca35ca1f8ed57fdabaed31))
* **ci:** enforce promotion script execution contract ([f27299a](https://github.com/NickolayMamonov/meet-backend-v3/commit/f27299a6a7230be9adaeefe02ca36dddcf90be1e))
* **ci:** keep workflow validation parser-focused ([62d72f4](https://github.com/NickolayMamonov/meet-backend-v3/commit/62d72f4856af4bb5018c6ef999dbe69dd3159018))
* **ci:** mark workflow validator executable ([4bedd7e](https://github.com/NickolayMamonov/meet-backend-v3/commit/4bedd7e510116c93cd59338d6c8b8760c6c1e981))
* **ci:** validate promotion environment policy shape ([172459d](https://github.com/NickolayMamonov/meet-backend-v3/commit/172459d02c30a1b0c483722ace2ff0e31c6e791a))
* **ci:** validate promotion environment policy shape ([da400c9](https://github.com/NickolayMamonov/meet-backend-v3/commit/da400c9837c84af128eeee12ac2977b7a963b567))
* **ci:** validate promotion workflow syntax ([46f47df](https://github.com/NickolayMamonov/meet-backend-v3/commit/46f47df88c328a12d312245e07bf705ae4f38cd9))
* close dev promotion admission and evidence gates ([fa7f147](https://github.com/NickolayMamonov/meet-backend-v3/commit/fa7f1472056fff26b4bdbde13fbca4e4dbba94c3))
* close dev promotion rework gates ([13ee040](https://github.com/NickolayMamonov/meet-backend-v3/commit/13ee04040c55c66cf9a5b7d53cf89caa6c6d6232))
* close promotion QA gates ([5617591](https://github.com/NickolayMamonov/meet-backend-v3/commit/56175912be93522e3164257a9c20ab4d22907610))
* close remaining promotion review gates ([55b933d](https://github.com/NickolayMamonov/meet-backend-v3/commit/55b933d830f7d5917a6d54c65995ba9ed5e54615))
* **deploy:** accept aligned image digest evidence ([ae83bf1](https://github.com/NickolayMamonov/meet-backend-v3/commit/ae83bf160902338657b7164fe1b1e8d18c9a5122))
* **deploy:** accept aligned image digest evidence ([10ca6b2](https://github.com/NickolayMamonov/meet-backend-v3/commit/10ca6b27f5299e403390609158a83f9821609107))
* **deploy:** bind promotion evidence to runtime probes ([a1b81d0](https://github.com/NickolayMamonov/meet-backend-v3/commit/a1b81d0a59f32daaa548f5d94d6ca23dde0e9b54))
* **deploy:** bound test VPS retention ([2739920](https://github.com/NickolayMamonov/meet-backend-v3/commit/27399202b2a9e92d2816749e12965a9f5368b5b3))
* **deploy:** bound test VPS retention ([2cfd63c](https://github.com/NickolayMamonov/meet-backend-v3/commit/2cfd63c5e8bf7dace7a3f4a3ffb952811743164d))
* **deploy:** close SMTP rollback findings ([31167dd](https://github.com/NickolayMamonov/meet-backend-v3/commit/31167ddf3664b3497d3b3a8bf77746c7290de514))
* **deploy:** close SMTP startup evidence gaps ([8d7194c](https://github.com/NickolayMamonov/meet-backend-v3/commit/8d7194c492b7fd8d99dd2c792415f543f8867940))
* **deploy:** close SMTP transaction findings ([b43fb54](https://github.com/NickolayMamonov/meet-backend-v3/commit/b43fb54ca39819d0154fc6999fe2820df72a2259))
* **deploy:** harden SMTP recovery state ([7d1898f](https://github.com/NickolayMamonov/meet-backend-v3/commit/7d1898fdfb37a9a1c81a90c608eb20cca87acc1a))
* **deploy:** harden SMTP transaction recovery ([cf3fdd0](https://github.com/NickolayMamonov/meet-backend-v3/commit/cf3fdd0b6a0cb7ec63cde0431c5f108893727159))
* **deploy:** mark SMTP tooling executable ([f74ec26](https://github.com/NickolayMamonov/meet-backend-v3/commit/f74ec26aa0a22b956e4adc78a0a5ed2a25bfdfdb))
* **deploy:** normalize Docker mount records ([fc1a00b](https://github.com/NickolayMamonov/meet-backend-v3/commit/fc1a00b07c338d821733b02112e30f350e6d063b))
* **deploy:** normalize Docker mount records ([47f5ac9](https://github.com/NickolayMamonov/meet-backend-v3/commit/47f5ac98a6ecbf26dfa8873faf25b75a0d7ea446))
* **deploy:** preserve observed promotion evidence ([b28f107](https://github.com/NickolayMamonov/meet-backend-v3/commit/b28f107b82120553ee180cfae9766c093f469ef6))
* **deploy:** reconcile SMTP transaction findings ([1f119f5](https://github.com/NickolayMamonov/meet-backend-v3/commit/1f119f5d90a44f86bd166c451e528b0ea5d5fc4f))
* **deploy:** restore SMTP rollback verification ([662f03e](https://github.com/NickolayMamonov/meet-backend-v3/commit/662f03e431128d3778e58b677ac229896413d494))
* **deploy:** satisfy probe shell validation ([06ec1e7](https://github.com/NickolayMamonov/meet-backend-v3/commit/06ec1e702f5c261d7fb7502de49b7094feb6f8f8))
* **deploy:** verify runtime Compose labels ([14dd6b8](https://github.com/NickolayMamonov/meet-backend-v3/commit/14dd6b85f8fba49752dc2bd58523c1a6ba38c0d1))
* **deploy:** verify runtime Compose labels ([4d4cf51](https://github.com/NickolayMamonov/meet-backend-v3/commit/4d4cf51593cebf1f4253449d1afab52cdf437e85))
* model paginated GitHub check responses ([7f42a2c](https://github.com/NickolayMamonov/meet-backend-v3/commit/7f42a2ce87d8b6fa21dbe27fa1ef3b277e6809c9))
* quote promotion refspecs for shellcheck ([113a6cb](https://github.com/NickolayMamonov/meet-backend-v3/commit/113a6cbecc15369b198b9d44cfb13a5c4adffcbd))
* **release:** anchor tooling fixtures ([5f59a61](https://github.com/NickolayMamonov/meet-backend-v3/commit/5f59a6162e6f8045aacd61d168c904b4af9273e6))
* **release:** anchor tooling fixtures ([328405f](https://github.com/NickolayMamonov/meet-backend-v3/commit/328405f4ffaa762ce8ea11dcb01fa2537f630ab1))
* **release:** continue exact empty v1.2.0 draft ([eadad24](https://github.com/NickolayMamonov/meet-backend-v3/commit/eadad246a0c394bf99b6616683577ec05987049c))
* **release:** continue exact empty v1.2.0 draft ([d152c3b](https://github.com/NickolayMamonov/meet-backend-v3/commit/d152c3ba1fe2685b57f6e232a1acbb46baa7e637))
* **release:** provision attestation buildx ([9af0723](https://github.com/NickolayMamonov/meet-backend-v3/commit/9af0723444f918594101999a4338b418607cbd01))
* **release:** provision attestation buildx ([4c69fb0](https://github.com/NickolayMamonov/meet-backend-v3/commit/4c69fb044b89d1304fdb1c77eab9a966959a4599))
* **release:** verify immutable attestations v0.2 ([a437707](https://github.com/NickolayMamonov/meet-backend-v3/commit/a437707f6b9491edb93cef5b41bc225fc0224f16))
* **release:** verify immutable attestations v0.2 ([0d60805](https://github.com/NickolayMamonov/meet-backend-v3/commit/0d60805acf4ce76d349b26ed728e937db3754411))
* run promotion shims through bash ([7dd4150](https://github.com/NickolayMamonov/meet-backend-v3/commit/7dd415052f198fff6350c12ff4bca767a6d02ea4))
* satisfy promotion shell lint ([7e51ebf](https://github.com/NickolayMamonov/meet-backend-v3/commit/7e51ebfad71b767338c4bd79fdab44ed20ac2824))
* validate promotion environment policies ([ec92451](https://github.com/NickolayMamonov/meet-backend-v3/commit/ec92451bb7901982c8cc253313d974b62ab5c3b6))

## [1.2.0](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.1.0...v1.2.0) (2026-08-15)


### Features

* **feed:** hide completed meetings ([#39](https://github.com/NickolayMamonov/meet-backend-v3/issues/39)) ([447b016](https://github.com/NickolayMamonov/meet-backend-v3/commit/447b0163e2e5d2d36e690cdf4fdaac8e0eeed875))
* harden future backend release publishing ([2adf2ad](https://github.com/NickolayMamonov/meet-backend-v3/commit/2adf2ade6035737ccc737ee04cbd88b258aa1772))


### Fixes

* **ci:** invoke release fixtures through bash ([da3d8c8](https://github.com/NickolayMamonov/meet-backend-v3/commit/da3d8c8fa8f280854bbcea4e965fe8018fd79b12))
* **ops:** bind SPKI drill to running backend ([ff707d3](https://github.com/NickolayMamonov/meet-backend-v3/commit/ff707d38f85bc0e1abfc09150310ad995f3578a3))
* **ops:** close SPKI drill gate blockers ([a85b5e4](https://github.com/NickolayMamonov/meet-backend-v3/commit/a85b5e4bddff54ab3fc291612a482499ea7f1210))
* **ops:** close SPKI drill review gaps ([0e89ec6](https://github.com/NickolayMamonov/meet-backend-v3/commit/0e89ec6fa7b7d50c430e9a64efe46f0050dfcad7))
* **release:** align image consistency identity ([f7c17b9](https://github.com/NickolayMamonov/meet-backend-v3/commit/f7c17b94dca04333d8e04a5483d989466f729411))
* **release:** align resumed image evidence ([4af9734](https://github.com/NickolayMamonov/meet-backend-v3/commit/4af973437cdbb7c3a7bba457d85e2117a6bc3871))
* **release:** allow published predecessor ([#40](https://github.com/NickolayMamonov/meet-backend-v3/issues/40)) ([0c2e418](https://github.com/NickolayMamonov/meet-backend-v3/commit/0c2e41850a15f55080159b6f37444b049519fe88))
* **release:** avoid shellcheck numeric redirection ([0a6cd5c](https://github.com/NickolayMamonov/meet-backend-v3/commit/0a6cd5c6d42a24a12653f6f77c3e2b383f16e894))
* **release:** bind draft visibility snapshots ([#44](https://github.com/NickolayMamonov/meet-backend-v3/issues/44)) ([457e936](https://github.com/NickolayMamonov/meet-backend-v3/commit/457e936a40a7e2940a25261ca8e6b0f247f25cc7))
* **release:** canonicalize protected body hash ([15bb91a](https://github.com/NickolayMamonov/meet-backend-v3/commit/15bb91a813a69342402f124f3f8733cca0c8726e))
* **release:** canonicalize protected body hash ([0a5a2c5](https://github.com/NickolayMamonov/meet-backend-v3/commit/0a5a2c5c30a0a53077efba8ed377d6d9eb066002))
* **release:** capture live protected history ([6cad4ea](https://github.com/NickolayMamonov/meet-backend-v3/commit/6cad4eaa76fa0f4541f4403203a131e89d51bdd6))
* **release:** capture live protected history ([9f182ea](https://github.com/NickolayMamonov/meet-backend-v3/commit/9f182ea4269977936baf9cbca72202468d634a99))
* **release:** close final publication gates ([61b628b](https://github.com/NickolayMamonov/meet-backend-v3/commit/61b628b18761f28c822d64d978cec3edb927ff11))
* **release:** close prepublication mutation races ([94d50b1](https://github.com/NickolayMamonov/meet-backend-v3/commit/94d50b1ad50e24828122c5ecf2b0022cce6ffbca))
* **release:** close protected v1.2 publication blockers ([2e7ead8](https://github.com/NickolayMamonov/meet-backend-v3/commit/2e7ead84b165f613b2bc3d8eebd3c82f96ea99f5))
* **release:** close publication rework gates ([47f7f4e](https://github.com/NickolayMamonov/meet-backend-v3/commit/47f7f4e8886286c15a5b8a503024845d10902968))
* **release:** correct Release Please bootstrap ([#26](https://github.com/NickolayMamonov/meet-backend-v3/issues/26)) ([85c4c3c](https://github.com/NickolayMamonov/meet-backend-v3/commit/85c4c3c8ad9e305f513eba088cb1f161a029e713))
* **release:** emit prerelease descriptor state ([8598a31](https://github.com/NickolayMamonov/meet-backend-v3/commit/8598a31e60d0bae784bebf43404f3b1e91d603e1))
* **release:** finish verified draft recovery ([#35](https://github.com/NickolayMamonov/meet-backend-v3/issues/35)) ([fe25222](https://github.com/NickolayMamonov/meet-backend-v3/commit/fe252227e5248af68e63448b7c970d7fe575dfd2))
* **release:** harden recovery mutation boundaries ([aeb095a](https://github.com/NickolayMamonov/meet-backend-v3/commit/aeb095a24400422c3529208997d9ff1e4c5e3f3f))
* **release:** inspect resumed image by digest ([#33](https://github.com/NickolayMamonov/meet-backend-v3/issues/33)) ([4bff290](https://github.com/NickolayMamonov/meet-backend-v3/commit/4bff2902511e8e739d7604bf120b121429e60aeb))
* **release:** keep source gates tag-independent ([4413d19](https://github.com/NickolayMamonov/meet-backend-v3/commit/4413d1971f0f855131ef0004961a15efe013825a))
* **release:** make resume fixture executable ([d977e98](https://github.com/NickolayMamonov/meet-backend-v3/commit/d977e98bdbc645eaea73a27c35b331e80cab17ec))
* **release:** make resume verifier executable ([90f7270](https://github.com/NickolayMamonov/meet-backend-v3/commit/90f7270caa3cbca05775ee5cd46d1c8645ed2cc8))
* **release:** mark asset uploader executable ([d1b5ecd](https://github.com/NickolayMamonov/meet-backend-v3/commit/d1b5ecd4111aeb95e52fe7fb0e14a1523ccf2afd))
* **release:** mark release guard scripts executable ([dd164c2](https://github.com/NickolayMamonov/meet-backend-v3/commit/dd164c2441437706aa42302f83cff4804d2c094f))
* **release:** mark upload fixture executable ([79fadb9](https://github.com/NickolayMamonov/meet-backend-v3/commit/79fadb99a1f450820ea4f1d75f08e276b81f908b))
* **release:** normalize empty action result ([d38dd06](https://github.com/NickolayMamonov/meet-backend-v3/commit/d38dd06f8c24ad1cd354f55b634ea39f6cd6e86c))
* **release:** normalize empty action result ([bded4d5](https://github.com/NickolayMamonov/meet-backend-v3/commit/bded4d57ac8c8b8a2bfe9b9cb693875d47ce9a1b))
* **release:** normalize publication fingerprints ([#34](https://github.com/NickolayMamonov/meet-backend-v3/issues/34)) ([d23c421](https://github.com/NickolayMamonov/meet-backend-v3/commit/d23c4215c78ee5e523a067de6b35490dbb81e6e4))
* **release:** recover empty canonical draft ([#43](https://github.com/NickolayMamonov/meet-backend-v3/issues/43)) ([88dd7f5](https://github.com/NickolayMamonov/meet-backend-v3/commit/88dd7f5280bc6dc8271d1ce616982c398adeaad9))
* **release:** recover verified draft releases ([5ef43c6](https://github.com/NickolayMamonov/meet-backend-v3/commit/5ef43c6435cbba5e1b64b2a8eba7cb8281244ad0))
* **release:** recover verified draft releases ([0c09eb5](https://github.com/NickolayMamonov/meet-backend-v3/commit/0c09eb5d616cdeac9c4021dcfbcb261ade301a83))
* **release:** remove stale snapshot variable ([0b704a7](https://github.com/NickolayMamonov/meet-backend-v3/commit/0b704a71a80128d89a69201b8573b4bd0ab578c6))
* **release:** repair quarantined backend release ([#36](https://github.com/NickolayMamonov/meet-backend-v3/issues/36)) ([c6e522c](https://github.com/NickolayMamonov/meet-backend-v3/commit/c6e522ca8a71077604df132f61a5f75547859d77))
* **release:** require release action authority ([#37](https://github.com/NickolayMamonov/meet-backend-v3/issues/37)) ([9d51c94](https://github.com/NickolayMamonov/meet-backend-v3/commit/9d51c943aec10ede74459a62dff8864bf0058efc))
* **release:** resolve created draft identity ([#42](https://github.com/NickolayMamonov/meet-backend-v3/issues/42)) ([e5aa812](https://github.com/NickolayMamonov/meet-backend-v3/commit/e5aa812a48e1af3f8abecfb6c0cdd3179f834350))
* **release:** resolve GHCR actor without user API ([aee7944](https://github.com/NickolayMamonov/meet-backend-v3/commit/aee7944e089523dda886c4eb67279a030ecea2f1))
* **release:** resolve GHCR actor without user API ([d0697a4](https://github.com/NickolayMamonov/meet-backend-v3/commit/d0697a4c9c4003536f9ee5cafb2c01c18060511f))
* **release:** resume evidence after registry writes ([13f8cba](https://github.com/NickolayMamonov/meet-backend-v3/commit/13f8cba8d5f2667e1b3de7bb5fc72b65dde48696))
* **release:** resume interrupted immutable publication ([8832574](https://github.com/NickolayMamonov/meet-backend-v3/commit/8832574979a63cc82c5ab338cd9ecdbb5f86f2fa))
* **release:** route read-only helpers through GitHub token ([f6a3750](https://github.com/NickolayMamonov/meet-backend-v3/commit/f6a37505a1dbe5cc942f12abda1fe0d4340bcfda))
* **release:** satisfy shellcheck fixture runner ([0bb4bd3](https://github.com/NickolayMamonov/meet-backend-v3/commit/0bb4bd3089caf651cc7c438b4af16216a78332f3))
* **release:** unify active descriptors ([#46](https://github.com/NickolayMamonov/meet-backend-v3/issues/46)) ([91e7f68](https://github.com/NickolayMamonov/meet-backend-v3/commit/91e7f688deabb6a54f8f141ae914574c01b1be1a))
* **release:** unify release asset fingerprint ([#38](https://github.com/NickolayMamonov/meet-backend-v3/issues/38)) ([91f4c70](https://github.com/NickolayMamonov/meet-backend-v3/commit/91f4c70a0620e96b75732bd931100baea85a8d31))
* **release:** use job token for protected reads ([8057e85](https://github.com/NickolayMamonov/meet-backend-v3/commit/8057e85711cf398beb2197d88dbc70d8f22fa169))

## [1.1.0](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.0.1...v1.1.0) (2026-08-11)


### Features

* **feed:** hide completed meetings ([#39](https://github.com/NickolayMamonov/meet-backend-v3/issues/39)) ([447b016](https://github.com/NickolayMamonov/meet-backend-v3/commit/447b0163e2e5d2d36e690cdf4fdaac8e0eeed875))


### Fixes

* **release:** align image consistency identity ([f7c17b9](https://github.com/NickolayMamonov/meet-backend-v3/commit/f7c17b94dca04333d8e04a5483d989466f729411))
* **release:** align resumed image evidence ([4af9734](https://github.com/NickolayMamonov/meet-backend-v3/commit/4af973437cdbb7c3a7bba457d85e2117a6bc3871))
* **release:** allow published predecessor ([#40](https://github.com/NickolayMamonov/meet-backend-v3/issues/40)) ([0c2e418](https://github.com/NickolayMamonov/meet-backend-v3/commit/0c2e41850a15f55080159b6f37444b049519fe88))
* **release:** avoid shellcheck numeric redirection ([0a6cd5c](https://github.com/NickolayMamonov/meet-backend-v3/commit/0a6cd5c6d42a24a12653f6f77c3e2b383f16e894))
* **release:** close prepublication mutation races ([94d50b1](https://github.com/NickolayMamonov/meet-backend-v3/commit/94d50b1ad50e24828122c5ecf2b0022cce6ffbca))
* **release:** finish verified draft recovery ([#35](https://github.com/NickolayMamonov/meet-backend-v3/issues/35)) ([fe25222](https://github.com/NickolayMamonov/meet-backend-v3/commit/fe252227e5248af68e63448b7c970d7fe575dfd2))
* **release:** harden recovery mutation boundaries ([aeb095a](https://github.com/NickolayMamonov/meet-backend-v3/commit/aeb095a24400422c3529208997d9ff1e4c5e3f3f))
* **release:** inspect resumed image by digest ([#33](https://github.com/NickolayMamonov/meet-backend-v3/issues/33)) ([4bff290](https://github.com/NickolayMamonov/meet-backend-v3/commit/4bff2902511e8e739d7604bf120b121429e60aeb))
* **release:** keep source gates tag-independent ([4413d19](https://github.com/NickolayMamonov/meet-backend-v3/commit/4413d1971f0f855131ef0004961a15efe013825a))
* **release:** make resume fixture executable ([d977e98](https://github.com/NickolayMamonov/meet-backend-v3/commit/d977e98bdbc645eaea73a27c35b331e80cab17ec))
* **release:** make resume verifier executable ([90f7270](https://github.com/NickolayMamonov/meet-backend-v3/commit/90f7270caa3cbca05775ee5cd46d1c8645ed2cc8))
* **release:** mark release guard scripts executable ([dd164c2](https://github.com/NickolayMamonov/meet-backend-v3/commit/dd164c2441437706aa42302f83cff4804d2c094f))
* **release:** normalize publication fingerprints ([#34](https://github.com/NickolayMamonov/meet-backend-v3/issues/34)) ([d23c421](https://github.com/NickolayMamonov/meet-backend-v3/commit/d23c4215c78ee5e523a067de6b35490dbb81e6e4))
* **release:** recover verified draft releases ([5ef43c6](https://github.com/NickolayMamonov/meet-backend-v3/commit/5ef43c6435cbba5e1b64b2a8eba7cb8281244ad0))
* **release:** recover verified draft releases ([0c09eb5](https://github.com/NickolayMamonov/meet-backend-v3/commit/0c09eb5d616cdeac9c4021dcfbcb261ade301a83))
* **release:** repair quarantined backend release ([#36](https://github.com/NickolayMamonov/meet-backend-v3/issues/36)) ([c6e522c](https://github.com/NickolayMamonov/meet-backend-v3/commit/c6e522ca8a71077604df132f61a5f75547859d77))
* **release:** require release action authority ([#37](https://github.com/NickolayMamonov/meet-backend-v3/issues/37)) ([9d51c94](https://github.com/NickolayMamonov/meet-backend-v3/commit/9d51c943aec10ede74459a62dff8864bf0058efc))
* **release:** resume evidence after registry writes ([13f8cba](https://github.com/NickolayMamonov/meet-backend-v3/commit/13f8cba8d5f2667e1b3de7bb5fc72b65dde48696))
* **release:** resume interrupted immutable publication ([8832574](https://github.com/NickolayMamonov/meet-backend-v3/commit/8832574979a63cc82c5ab338cd9ecdbb5f86f2fa))
* **release:** satisfy shellcheck fixture runner ([0bb4bd3](https://github.com/NickolayMamonov/meet-backend-v3/commit/0bb4bd3089caf651cc7c438b4af16216a78332f3))
* **release:** unify release asset fingerprint ([#38](https://github.com/NickolayMamonov/meet-backend-v3/issues/38)) ([91f4c70](https://github.com/NickolayMamonov/meet-backend-v3/commit/91f4c70a0620e96b75732bd931100baea85a8d31))

## [1.0.1](https://github.com/NickolayMamonov/meet-backend-v3/compare/v1.0.0...v1.0.1) (2026-08-10)


### Fixes

* **release:** correct Release Please bootstrap ([#26](https://github.com/NickolayMamonov/meet-backend-v3/issues/26)) ([85c4c3c](https://github.com/NickolayMamonov/meet-backend-v3/commit/85c4c3c8ad9e305f513eba088cb1f161a029e713))

## Changelog

All notable backend releases are recorded here by Release Please.
