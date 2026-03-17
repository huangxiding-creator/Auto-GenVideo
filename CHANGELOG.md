# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- Network connectivity check at startup
- DNS resolution verification
- Enhanced wait parameters for report generation
- Comprehensive error recovery with 3-retry mechanism
- GitHub-standard documentation (README, CONTRIBUTING, LICENSE)

### Changed
- Improved constants organization
- Enhanced utils module with network functions

## [1.0.0] - 2024-03-01

### Added
- Initial release
- Auto-login authentication with browser persistence
- Notebook management (create, list, delete)
- Batch source upload (PDF, MD, Word, etc.)
- Processing progress monitoring
- Chat configuration with custom personas
- Outline generation
- Deep Research integration
- Chapter-by-chapter content generation
- McKinsey quality standard checking
- DOCX export and merge
- Enterprise WeChat and email notifications
- Checkpoint/resume functionality
- Quota management and rate limiting
- Comprehensive error handling

### Features
- **10-Step Workflow**: Complete automated book writing pipeline
- **Smart Authentication**: Browser-based login with persistent storage
- **Batch Processing**: Handle multiple book projects simultaneously
- **Quality Assurance**: Built-in quality scoring (target: 80+)
- **Progress Tracking**: Real-time status updates and notifications
- **Fault Tolerance**: Automatic retry, error recovery, and resume

### Technical
- Built on `notebooklm-py` library
- Async/await architecture
- Modular design for extensibility
- Rich console output with progress indicators

## [0.9.0] - 2024-02-15

### Added
- Beta release
- Core notebook operations
- Basic chapter generation
- Simple notification system

---

## Version History Summary

| Version | Date | Highlights |
|---------|------|------------|
| 1.0.0 | 2024-03-01 | First stable release |
| 0.9.0 | 2024-02-15 | Beta release |

---

[Unreleased]: https://github.com/your-username/Auto-WriteBook/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/your-username/Auto-WriteBook/releases/tag/v1.0.0
[0.9.0]: https://github.com/your-username/Auto-WriteBook/releases/tag/v0.9.0
