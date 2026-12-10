# Changelog

## 1.0.0 (2026-12-10)


### ⚠ BREAKING CHANGES

* Build and run the RF transmitter with Cargo from rf_transmitter. The capture command now runs from its own uv project.

### Features

* **api:** represent unknown plug state explicitly ([39fa070](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/39fa07055616be3fef886169e2084dcf6928ccd7))
* **api:** return Commitment Issues metadata as JSON ([069040a](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/069040a82e6f9777a68963de3508b42fdfa36afa))
* **mqtt:** make MQTT a default-enabled Cargo feature ([289089b](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/289089bcbcde3db2d1ff5df13047c218a1bea9e5))
* rewrite the RF transmitter in Rust ([b0e3cf9](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/b0e3cf9669bf51deaafbe328ec39af7adfde5612))
* **scanner:** shorten repeated RF frames for replay ([5cc3f60](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/5cc3f602654d77a470bc793c6b66e9c2bcf11a7d))
* **transmitter:** make FT232H opt-in and use the FTDI embedded HAL ([92b43ff](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/92b43ff9db2910a96b2cfa365c8f8b1145eb268d))


### Bug Fixes

* **mqtt:** preserve discovery IDs with sha2 0.11 ([fed1fb4](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/fed1fb48f58b82070b0aae011d35b513432ab0dd))

## [0.5.0](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/compare/v0.4.0...v0.5.0) (2026-12-08)


### Features

* Add full HTTP Support for the Transmitter ([f1d2151](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/f1d2151a419787c853211c1f1f8f439ff22c8097))
* add sigrok scanning script ([6c34069](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/6c34069298e845c9f650b33fd925e36d1ffb6ee3))
* **api:** expose RF commands by plug address and state ([ea21b12](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/ea21b12d325f323446527bdb98c75b00e93b631f))
* **capture:** record and store binary DIP switch patterns ([7542d86](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/7542d86862b30e1c2f8d62ba71d4104831d40ef7))
* **mqtt:** discover RF plug controls in Home Assistant ([23918bb](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/23918bbc25c9fcf6414676cb3a9d4b939dbb19e6))
* **node-red:** wire plug controls to the HTTP API ([9ecb285](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/9ecb2850e9ffeb11242e03db350989e459a02365))
* **rf:** support the FT232H USB transmitter ([b131985](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/b13198574da2219668205878392b0f663e2d6bdc))


### Bug Fixes

* .gitignore not ignoring captures folder correctly ([54e46c4](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/54e46c4c69764008140c16412735d6e6f395def2))
* Add Noise Filtering for the Scanner file ([2babd5a](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/2babd5ac0ae1bcc1607ebd9f9c8aeaafecd8350b))
* **docs:** refresh Draw.io diagram URLs on GitHub ([7b49a84](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/7b49a842a15ed0e1fcb9e8f33e80cbc9e0037070))
* **docs:** remove uncessary diagrams ([ac95e8f](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/ac95e8fcfcda7ee6c22749d47145e50c327cc83b))
* **docs:** render editable Draw.io SVGs in Markdown ([99468ee](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/99468ee916c3003c0d188e00e9642206c50d7df8))
* **release:** sync Python project and lockfile versions ([3c4b4a2](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/3c4b4a2ecd29f660500eddc6f66e7b4a374e2a25))
* use the correct amount of buttons and refactor the endpoints ([e0dc050](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/e0dc0507c6a8f80d8f2ca12d37964a5cf12f55ad))


### Documentation

* add Python API examples and Pi deployment instructions ([9fdde89](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/9fdde89464a26daebf7634c994a06ba1e42fdbe9))

## [0.4.0](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/compare/v0.3.1...v0.4.0) (2026-09-06)


### Features

* add continuous build and better timing mechanism ([e7edb1c](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/e7edb1cf1ff82ae1c9645ad3644e38c2afd5d418))


### Bug Fixes

* **ci:** Make Dependabot updates Monthly ([1fd3932](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/1fd393296773c84a369065c41a062267af4f1ee6))
* **ci:** make the CI only build dockers on releases ([db8cd99](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/db8cd9940e8887cabb0e232e781e4ac82527daf0))


### Reverts

* python sleep statement change ([a05f91c](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/a05f91c2cab00f95f4c47166f8c3d7809031a4ba))

## [0.3.1](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/compare/v0.3.0...v0.3.1) (2026-03-08)


### Documentation

* migrate to svgs rather than pngs ([9da2188](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/9da2188a83fabaf9dda14317dc5075d7c95af052))

## [0.3.0](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/compare/v0.2.2...v0.3.0) (2026-03-08)


### Features

* add docker compose linter ([3b70a73](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/3b70a73d486b03c67790e6903edf3e2303fa33b1))

## [0.2.2](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/compare/v0.2.1...v0.2.2) (2026-02-08)

### Bug Fixes

* Change Dependabot directory for Docker updates ([0bf8284](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/0bf82849304ab9313338bffa7d7ef64c78daa2b5))

## [0.2.1](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/compare/v0.2.0...v0.2.1) (2026-02-07)

### Bug Fixes

* uv docker image does not have arm support ([b13dcae](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/b13dcae83902ad13f2720e027786e9adf39a7ef8))

## [0.2.0](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/compare/v0.1.0...v0.2.0) (2026-02-07)

### Features

* add automerge ([3c2e3c6](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/3c2e3c68a30525e726fefb14a685f577806235b5))
* Add Dependabot ([ff21d67](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/ff21d677f99d3030909983de2154cbe83935a566))
* Add release please ([46951ee](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/46951ee53aebc1c9ad383b82efc743accaa1f2e0))
* **ci:** Add MegaLinter ([dbe06ce](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/dbe06ce2017b4ab9e7ae18fdfb87331311f7812d))
* **ci:** Add Megalinter configuration ([acebc23](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/acebc23a618874c5f9cd6a617d8ea5db3664586a))

### Bug Fixes

* **ci:** Fix Dependabot configuration ([3594067](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/3594067ed034c684cf8a36c0052acaf192703286))
* Migrate to UV ([8149d9f](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/8149d9fe219c627eacf505ba89435a3194a12b24))

### Documentation

* Add Megalinter badge ([45c1821](https://github.com/ScottGibb/Smart-RF-Plug-Transmitter/commit/45c18219455ec236d3481e11a3479ff96ba94677))
