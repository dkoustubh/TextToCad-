import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { STLLoader } from 'three/addons/loaders/STLLoader.js';

/* =========================================================================
   ATS Engineering AI — Text-to-CAD Workbench Application Logic
   ========================================================================= */

class CADWorkbench {
  constructor() {
    this.currentProject = null;
    this.currentVersion = null;
    this.projects = [];
    this.sessionId = `session_${Math.random().toString(36).substring(2, 9)}`;
    
    // Viewport & Shading State
    this.displayMode = 'edges'; // 'edges', 'solid', 'wireframe', 'xray', 'transparent', 'section'
    this.isOrthographic = false;
    this.helpersState = {
      grid: true,
      axes: true,
      'plane-xy': true,
      'plane-xz': false,
      'plane-yz': false,
      bbox: false
    };

    // Three.js State
    this.currentMesh = null;
    this.edgeMesh = null;
    this.bboxHelper = null;
    this.highlightMesh = null;
    this.selectedFaceIndex = null;
    this.clippingPlanes = [];

    // Theme
    this.currentTheme = localStorage.getItem('cad_workbench_theme') || 'light';
    this.expandedProjects = new Set();

    this.initDOM();
    this.initThreeJS();
    this.initGizmo();
    this.initWebSocket();
    this.initTheme();
    const urlParams = new URLSearchParams(window.location.search);
    const qProject = urlParams.get('project');
    const qVersion = urlParams.get('version');
    this.loadProjects(qProject, true, qVersion);
    this.checkInventorStatus();
    setInterval(() => this.checkInventorStatus(), 15000);
  }

  /* -------------------------------------------------------------------------
     1. DOM Initializations & Event Listeners
     ------------------------------------------------------------------------- */
  initDOM() {
    this.canvas = document.getElementById('cad-canvas');
    this.gizmoCanvas = document.getElementById('axis-gizmo');
    this.viewportContainer = document.getElementById('viewportContainer');

    // Toolbar elements
    this.themeToggleBtn = document.getElementById('themeToggleBtn');
    this.themeIcon = document.getElementById('themeIcon');
    this.projectSelect = document.getElementById('projectSelect');
    this.versionBadge = document.getElementById('versionBadge');
    this.projectTreeList = document.getElementById('projectTreeList');
    this.projectCount = document.getElementById('projectCount');
    this.versionList = document.getElementById('versionList');
    this.versionCount = document.getElementById('versionCount');
    this.fileList = document.getElementById('fileList');

    // Prompt bar elements
    this.promptInput = document.getElementById('promptInput');
    this.btnGenerate = document.getElementById('btnGenerate');
    this.generateBtnText = document.getElementById('generateBtnText');
    this.generateBtnIcon = document.getElementById('generateBtnIcon');
    this.btnClearPrompt = document.getElementById('btnClearPrompt');
    this.btnAttachRef = document.getElementById('btnAttachRef');

    // Viewport Toolbar Buttons
    this.btnFit = document.getElementById('btnFit');
    this.btnResetCam = document.getElementById('btnResetCam');
    this.btnToggleCam = document.getElementById('btnToggleCam');

    // Empty state
    this.emptyState = document.getElementById('viewportEmptyState');
    this.samplePromptChip = document.getElementById('samplePromptChip');
    this.btnEmptyGenerate = document.getElementById('btnEmptyGenerate');

    // Modals
    this.settingsModal = document.getElementById('settingsModal');
    this.codeModal = document.getElementById('codeModal');
    this.newProjectModal = document.getElementById('newProjectModal');

    // Bind Event Listeners
    this.bindEvents();
  }

  bindEvents() {
    // Theme toggle
    this.themeToggleBtn.addEventListener('click', () => {
      this.currentTheme = this.currentTheme === 'dark' ? 'light' : 'dark';
      this.applyTheme(this.currentTheme);
    });

    // Project selection
    this.projectSelect.addEventListener('change', (e) => {
      this.selectProject(e.target.value);
    });

    // Fullscreen
    document.getElementById('fullscreenBtn').addEventListener('click', () => {
      if (!document.fullscreenElement) {
        document.documentElement.requestFullscreen();
      } else {
        document.exitFullscreen();
      }
    });

    // Prompt bar input auto-resize & enter to submit
    this.promptInput.addEventListener('input', () => {
      this.promptInput.style.height = 'auto';
      this.promptInput.style.height = Math.min(this.promptInput.scrollHeight, 120) + 'px';
    });

    this.promptInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        this.handleGenerate();
      }
    });

    this.btnGenerate.addEventListener('click', () => this.handleGenerate());
    this.btnClearPrompt.addEventListener('click', () => {
      this.promptInput.value = '';
      this.promptInput.style.height = '38px';
    });

    if (this.btnAttachRef) {
      this.btnAttachRef.addEventListener('click', () => {
        alert('Attach Reference: Engineering drawings (.dxf, .png, .pdf) or STEP reference files can be linked here.');
      });
    }

    if (this.btnEmptyGenerate) {
      this.btnEmptyGenerate.addEventListener('click', () => {
        this.promptInput.focus();
      });
    }

    // Template chips
    document.querySelectorAll('.chip-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        this.promptInput.value = btn.dataset.prompt;
        this.promptInput.focus();
      });
    });

    // Viewport Camera Presets
    this.btnFit.addEventListener('click', () => this.fitCameraToBounds());
    this.btnResetCam.addEventListener('click', () => this.resetCamera());
    this.btnToggleCam.addEventListener('click', () => this.toggleCameraMode());

    document.querySelectorAll('.cam-preset').forEach(btn => {
      btn.addEventListener('click', () => this.setCameraPreset(btn.dataset.preset));
    });

    // Display modes
    document.querySelectorAll('.mode-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.mode-btn').forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        this.setDisplayMode(btn.dataset.mode);
      });
    });

    // Helper toggles
    document.querySelectorAll('.helper-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        const helper = btn.dataset.helper;
        this.helpersState[helper] = !this.helpersState[helper];
        btn.classList.toggle('active', this.helpersState[helper]);
        this.updateHelpers();
      });
    });

    // Inspector Tabs
    document.querySelectorAll('.tab-btn').forEach(btn => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.tab-btn').forEach(b => b.classList.remove('active'));
        document.querySelectorAll('.tab-content').forEach(c => c.classList.remove('active'));
        btn.classList.add('active');
        const tabId = `tab-${btn.dataset.tab}`;
        const target = document.getElementById(tabId);
        if (target) target.classList.add('active');
      });
    });

    // Download Buttons
    document.getElementById('btnDownloadStep').addEventListener('click', () => this.downloadCurrentFile('model.step'));
    document.getElementById('btnDownloadStl').addEventListener('click', () => this.downloadCurrentFile('model.stl'));
    document.getElementById('btnDownloadGlb').addEventListener('click', () => this.downloadCurrentFile('model.glb'));
    document.getElementById('btnDownloadPy').addEventListener('click', () => this.downloadCurrentFile('model.py'));

    // Project action buttons
    document.getElementById('btnNewProject').addEventListener('click', () => this.openModal('newProjectModal'));
    document.getElementById('btnNewModel').addEventListener('click', () => {
      this.promptInput.value = '';
      this.promptInput.placeholder = 'Describe a new CAD model...';
      this.promptInput.focus();
    });

    document.getElementById('btnDuplicate').addEventListener('click', () => this.duplicateProject());
    document.getElementById('btnRestoreVersion').addEventListener('click', () => this.restoreCurrentVersion());
    document.getElementById('btnDeleteVersion').addEventListener('click', () => this.deleteCurrentVersion());

    // Settings Modal
    document.getElementById('settingsBtn').addEventListener('click', () => this.openModal('settingsModal'));
    document.getElementById('btnSaveSettings').addEventListener('click', () => {
      localStorage.setItem('cad_vllm_base', document.getElementById('settingVllmBase').value);
      localStorage.setItem('cad_workstation_ip', document.getElementById('settingWorkstationIp').value);
      this.closeModal('settingsModal');
    });

    // Modals close buttons
    document.querySelectorAll('.close-modal').forEach(btn => {
      btn.addEventListener('click', () => this.closeModal(btn.dataset.modal));
    });

    // New Project Confirm
    document.getElementById('btnConfirmCreateProject').addEventListener('click', () => {
      const name = document.getElementById('newProjectNameInput').value.trim() || 'New Mounting Part';
      this.createNewProject(name);
      this.closeModal('newProjectModal');
    });

    // Copy code button in Code modal
    document.getElementById('btnCopyCode').addEventListener('click', () => {
      const text = document.getElementById('codeContent').innerText;
      navigator.clipboard.writeText(text).then(() => {
        alert('Copied to clipboard!');
      });
    });

    // File item click in sidebar
    this.fileList.addEventListener('click', (e) => {
      const item = e.target.closest('.file-item');
      if (!item) return;
      const fileName = item.dataset.file;
      this.handleFileItemClick(fileName);
    });

    // Window resize
    window.addEventListener('resize', () => this.onWindowResize());

    // Autodesk Inventor Live Dispatch
    const btnOpenPart = document.getElementById('btnOpenInventorPart');
    const btnOpenAsm = document.getElementById('btnOpenInventorAsm');
    const sideBtnPart = document.getElementById('sideBtnOpenIpt');
    const sideBtnAsm = document.getElementById('sideBtnOpenIam');
    const pill = document.getElementById('inventorStatusPill');

    if (btnOpenPart) btnOpenPart.addEventListener('click', () => this.openInInventor(false));
    if (btnOpenAsm) btnOpenAsm.addEventListener('click', () => this.openInInventor(true));
    if (sideBtnPart) sideBtnPart.addEventListener('click', () => this.openInInventor(false));
    if (sideBtnAsm) sideBtnAsm.addEventListener('click', () => this.openInInventor(true));
    if (pill) pill.addEventListener('click', () => this.checkInventorStatus(true));

    // Fast FEA Simulation trigger
    const btnRunFEA = document.getElementById('btnRunFEA');
    if (btnRunFEA) btnRunFEA.addEventListener('click', () => this.runCustomFEA());

    // Parametric "Save as Version" trigger
    const btnSaveParam = document.getElementById('btnSaveParamVersion');
    if (btnSaveParam) btnSaveParam.addEventListener('click', () => this.applyParametricUpdate(true));
  }

  /* -------------------------------------------------------------------------
     2. Three.js Viewport & Lighting Setup
     ------------------------------------------------------------------------- */
  initThreeJS() {
    const width = this.viewportContainer.clientWidth;
    const height = this.viewportContainer.clientHeight;

    // Scene
    this.scene = new THREE.Scene();

    // Cameras
    const aspect = width / height;
    this.perspCamera = new THREE.PerspectiveCamera(45, aspect, 0.1, 5000);
    this.perspCamera.position.set(160, 140, 200);

    const d = 150;
    this.orthoCamera = new THREE.OrthographicCamera(-d * aspect, d * aspect, d, -d, 0.1, 5000);
    this.orthoCamera.position.set(160, 140, 200);

    this.activeCamera = this.perspCamera;

    // WebGL Renderer
    this.renderer = new THREE.WebGLRenderer({
      canvas: this.canvas,
      antialias: true,
      alpha: true,
      preserveDrawingBuffer: true
    });
    this.renderer.setSize(width, height);
    this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    this.renderer.localClippingEnabled = true;

    // OrbitControls
    this.controls = new OrbitControls(this.activeCamera, this.canvas);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    this.controls.screenSpacePanning = true;
    this.controls.target.set(0, 0, 0);

    // Studio Lighting
    this.setupLighting();

    // CAD Helpers: Engineering Grid, Triad, Reference Planes
    this.setupHelpers();

    // Raycaster for Selection
    this.raycaster = new THREE.Raycaster();
    this.mouse = new THREE.Vector2();
    this.setupRaycasting();

    // Animation Render Loop
    this.animate = this.animate.bind(this);
    requestAnimationFrame(this.animate);
  }

  setupLighting() {
    this.ambientLight = new THREE.AmbientLight(0xffffff, 0.65);
    this.scene.add(this.ambientLight);

    this.dirLight1 = new THREE.DirectionalLight(0xffffff, 0.85);
    this.dirLight1.position.set(200, 300, 200);
    this.dirLight1.castShadow = true;
    this.scene.add(this.dirLight1);

    this.dirLight2 = new THREE.DirectionalLight(0x90b0e0, 0.45);
    this.dirLight2.position.set(-200, -100, -200);
    this.scene.add(this.dirLight2);

    this.hemiLight = new THREE.HemisphereLight(0xffffff, 0x444455, 0.4);
    this.scene.add(this.hemiLight);
  }

  setupHelpers() {
    this.helpersGroup = new THREE.Group();
    this.scene.add(this.helpersGroup);

    // 1. Engineering Grid (200x200mm, 20 divisions = 10mm major lines)
    const gridSize = 300;
    const gridDivs = 30;
    this.gridHelper = new THREE.GridHelper(gridSize, gridDivs, 0x3b82f6, 0x272e3f);
    this.gridHelper.position.y = -0.05;
    this.helpersGroup.add(this.gridHelper);

    // 2. Coordinate Origin Triad
    this.axesHelper = new THREE.AxesHelper(40);
    this.axesHelper.renderOrder = 2;
    this.helpersGroup.add(this.axesHelper);

    // 3. Selectable Reference Planes (XY, XZ, YZ)
    const planeSize = 200;
    const createPlane = (normal, color, name) => {
      const geom = new THREE.PlaneGeometry(planeSize, planeSize);
      const mat = new THREE.MeshBasicMaterial({
        color: color,
        transparent: true,
        opacity: 0.08,
        side: THREE.DoubleSide,
        depthWrite: false
      });
      const mesh = new THREE.Mesh(geom, mat);
      mesh.name = name;

      // Add border wire
      const edges = new THREE.EdgesGeometry(geom);
      const lineMat = new THREE.LineBasicMaterial({ color: color, transparent: true, opacity: 0.35 });
      const wire = new THREE.LineSegments(edges, lineMat);
      mesh.add(wire);
      return mesh;
    };

    // XY Plane (Horizontal / Z-up in build123d coordinate space)
    this.planeXY = createPlane(new THREE.Vector3(0, 0, 1), 0x3b82f6, 'plane-xy');
    this.planeXY.rotation.x = Math.PI / 2;
    this.helpersGroup.add(this.planeXY);

    // XZ Plane (Vertical front)
    this.planeXZ = createPlane(new THREE.Vector3(0, 1, 0), 0x10b981, 'plane-xz');
    this.helpersGroup.add(this.planeXZ);

    // YZ Plane (Vertical side)
    this.planeYZ = createPlane(new THREE.Vector3(1, 0, 0), 0xf97316, 'plane-yz');
    this.planeYZ.rotation.y = Math.PI / 2;
    this.helpersGroup.add(this.planeYZ);

    this.updateHelpers();
  }

  updateHelpers() {
    this.gridHelper.visible = this.helpersState.grid;
    this.axesHelper.visible = this.helpersState.axes;
    this.planeXY.visible = this.helpersState['plane-xy'];
    this.planeXZ.visible = this.helpersState['plane-xz'];
    this.planeYZ.visible = this.helpersState['plane-yz'];
    if (this.bboxHelper) {
      this.bboxHelper.visible = this.helpersState.bbox;
    }
  }

  /* -------------------------------------------------------------------------
     3. 3D Orientation Axis Gizmo (Corner Indicator)
     ------------------------------------------------------------------------- */
  initGizmo() {
    this.gizmoRenderer = new THREE.WebGLRenderer({
      canvas: this.gizmoCanvas,
      antialias: true,
      alpha: true
    });
    this.gizmoRenderer.setSize(90, 90);
    this.gizmoRenderer.setPixelRatio(window.devicePixelRatio);

    this.gizmoScene = new THREE.Scene();
    this.gizmoCamera = new THREE.PerspectiveCamera(50, 1, 0.1, 100);
    this.gizmoCamera.position.set(0, 0, 50);

    // Create Axis arrows for Gizmo
    const createAxis = (dir, color, label) => {
      const arrow = new THREE.ArrowHelper(dir, new THREE.Vector3(0, 0, 0), 18, color, 4, 3);
      this.gizmoScene.add(arrow);
      return arrow;
    };

    createAxis(new THREE.Vector3(1, 0, 0), 0xef4444, 'X'); // Red
    createAxis(new THREE.Vector3(0, 1, 0), 0x10b981, 'Y'); // Green
    createAxis(new THREE.Vector3(0, 0, 1), 0x3b82f6, 'Z'); // Blue
  }

  /* -------------------------------------------------------------------------
     4. Raycasting & Geometry Selection Inspection
     ------------------------------------------------------------------------- */
  setupRaycasting() {
    this.selectionBadge = document.getElementById('selectionBadge');
    this.selectionType = document.getElementById('selectionType');
    this.selectionNormal = document.getElementById('selectionNormal');
    this.selectionArea = document.getElementById('selectionArea');

    this.canvas.addEventListener('pointerdown', (e) => {
      // Only handle left click on canvas
      if (e.button !== 0) return;
      const rect = this.canvas.getBoundingClientRect();
      this.mouse.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      this.mouse.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;

      this.raycaster.setFromCamera(this.mouse, this.activeCamera);
      if (!this.currentMesh) return;

      const intersects = this.raycaster.intersectObject(this.currentMesh, true);
      if (intersects.length > 0) {
        const hit = intersects[0];
        this.selectFace(hit);
      } else {
        this.clearSelection();
      }
    });
  }

  selectFace(hit) {
    if (!hit || !hit.face) return;
    const normal = hit.face.normal.clone();
    normal.transformDirection(hit.object.matrixWorld);

    // Calculate triangle area
    const geom = hit.object.geometry;
    let area = 0;
    if (geom && geom.attributes.position && hit.faceIndex !== undefined) {
      const pos = geom.attributes.position;
      const a = new THREE.Vector3().fromBufferAttribute(pos, hit.face.a);
      const b = new THREE.Vector3().fromBufferAttribute(pos, hit.face.b);
      const c = new THREE.Vector3().fromBufferAttribute(pos, hit.face.c);
      const ab = new THREE.Vector3().subVectors(b, a);
      const ac = new THREE.Vector3().subVectors(c, a);
      area = (ab.cross(ac).length() / 2).toFixed(2);
    }

    // Update Selection Badge
    this.selectionType.innerText = `FACE #${hit.faceIndex}`;
    this.selectionNormal.innerText = `Normal: [${normal.x.toFixed(2)}, ${normal.y.toFixed(2)}, ${normal.z.toFixed(2)}]`;
    this.selectionArea.innerText = `Face Area: ${area} mm²`;
    this.selectionBadge.style.display = 'block';

    // Update Inspector Tab Geometry
    document.getElementById('selElemName').innerText = `Face #${hit.faceIndex}`;
    document.getElementById('selElemNormal').innerText = `[${normal.x.toFixed(2)}, ${normal.y.toFixed(2)}, ${normal.z.toFixed(2)}]`;
    document.getElementById('selElemArea').innerText = `${area} mm²`;
  }

  clearSelection() {
    if (this.selectionBadge) this.selectionBadge.style.display = 'none';
    document.getElementById('selElemName').innerText = 'None';
    document.getElementById('selElemNormal').innerText = '--';
    document.getElementById('selElemArea').innerText = '-- mm²';
  }

  /* -------------------------------------------------------------------------
     5. Model Loading (GLB / STL) & CAD Shading
     ------------------------------------------------------------------------- */
  async loadModelFromURL(url, isStl = false) {
    this.emptyState.style.display = 'none';
    this.clearSelection();

    if (this.currentMesh) {
      this.scene.remove(this.currentMesh);
      if (this.currentMesh.geometry) this.currentMesh.geometry.dispose();
      this.currentMesh = null;
    }
    if (this.edgeMesh) {
      this.scene.remove(this.edgeMesh);
      if (this.edgeMesh.geometry) this.edgeMesh.geometry.dispose();
      this.edgeMesh = null;
    }
    if (this.bboxHelper) {
      this.scene.remove(this.bboxHelper);
      this.bboxHelper = null;
    }

    const onGeomLoaded = (geom) => {
      geom.computeVertexNormals();
      geom.computeBoundingBox();
      const box = geom.boundingBox;
      const sizeX = box.max.x - box.min.x;
      const sizeY = box.max.y - box.min.y;
      const sizeZ = box.max.z - box.min.z;
      const maxDim = Math.max(sizeX, sizeY, sizeZ);
      
      // Auto-detect unit: if bounding dimensions are in meters (< 2.0), scale to mm
      if (maxDim < 2.0 && maxDim > 0.00001) {
        geom.scale(1000, 1000, 1000);
      }
      
      geom.center();
      this.applyGeometryToScene(geom);
    };

    const cleanUrl = (url || '').split('?')[0].toLowerCase();
    const isStlFile = isStl || cleanUrl.endsWith('.stl') || url.includes('.stl');

    try {
      if (isStlFile) {
        const loader = new STLLoader();
        loader.load(url, onGeomLoaded, undefined, (err) => {
          console.warn('STL load error:', err);
        });
      } else {
        const loader = new GLTFLoader();
        loader.load(url, (gltf) => {
          let targetGeom = null;
          gltf.scene.traverse((child) => {
            if (child.isMesh && !targetGeom) {
              targetGeom = child.geometry.clone();
            }
          });
          if (targetGeom) {
            onGeomLoaded(targetGeom);
          } else if (this.currentVersion && this.currentVersion.stl_url) {
            this.loadModelFromURL(this.currentVersion.stl_url, true);
          }
        }, undefined, (err) => {
          console.warn('GLB load error, trying STL fallback:', err);
          if (this.currentVersion && this.currentVersion.stl_url) {
            this.loadModelFromURL(this.currentVersion.stl_url, true);
          }
        });
      }
    } catch (e) {
      console.error('Model load exception:', e);
    }
  }

  applyGeometryToScene(geometry) {
    // Primary Solid Material
    this.cadMaterial = new THREE.MeshStandardMaterial({
      color: this.currentTheme === 'dark' ? 0x94a3b8 : 0x64748b,
      metalness: 0.15,
      roughness: 0.35,
      side: THREE.DoubleSide
    });

    this.currentMesh = new THREE.Mesh(geometry, this.cadMaterial);
    this.currentMesh.castShadow = true;
    this.currentMesh.receiveShadow = true;
    this.scene.add(this.currentMesh);

    // Sharp CAD Edges
    const edgesGeom = new THREE.EdgesGeometry(geometry, 25);
    const edgeColor = this.currentTheme === 'dark' ? 0x1e293b : 0x0f172a;
    this.edgeMaterial = new THREE.LineBasicMaterial({ color: edgeColor, linewidth: 1.5 });
    this.edgeMesh = new THREE.LineSegments(edgesGeom, this.edgeMaterial);
    this.scene.add(this.edgeMesh);

    // Bounding Box Helper
    this.bboxHelper = new THREE.BoxHelper(this.currentMesh, 0x06b6d4);
    this.bboxHelper.visible = this.helpersState.bbox;
    this.scene.add(this.bboxHelper);

    // Update display mode materials
    this.applyDisplayMode();

    // Fit camera
    this.fitCameraToBounds();
  }

  setDisplayMode(mode) {
    this.displayMode = mode;
    this.applyDisplayMode();
  }

  applyDisplayMode() {
    if (!this.currentMesh || !this.cadMaterial) return;

    // Reset properties
    this.cadMaterial.wireframe = false;
    this.cadMaterial.transparent = false;
    this.cadMaterial.opacity = 1.0;
    this.cadMaterial.depthWrite = true;
    this.cadMaterial.clippingPlanes = [];
    if (this.edgeMesh) this.edgeMesh.visible = false;

    switch (this.displayMode) {
      case 'edges':
        this.cadMaterial.color.setHex(this.currentTheme === 'dark' ? 0x94a3b8 : 0x64748b);
        if (this.edgeMesh) this.edgeMesh.visible = true;
        break;
      case 'solid':
        this.cadMaterial.color.setHex(this.currentTheme === 'dark' ? 0xa0aec0 : 0x718096);
        break;
      case 'wireframe':
        this.cadMaterial.wireframe = true;
        break;
      case 'xray':
        this.cadMaterial.transparent = true;
        this.cadMaterial.opacity = 0.45;
        this.cadMaterial.depthWrite = false;
        if (this.edgeMesh) this.edgeMesh.visible = true;
        break;
      case 'transparent':
        this.cadMaterial.transparent = true;
        this.cadMaterial.opacity = 0.7;
        this.cadMaterial.roughness = 0.1;
        this.cadMaterial.metalness = 0.8;
        if (this.edgeMesh) this.edgeMesh.visible = true;
        break;
      case 'section':
        // Section cutaway along Z plane
        const clipPlane = new THREE.Plane(new THREE.Vector3(0, 0, -1), 0);
        this.cadMaterial.clippingPlanes = [clipPlane];
        this.cadMaterial.clipShadows = true;
        if (this.edgeMesh) this.edgeMesh.visible = true;
        break;
    }
  }

  /* -------------------------------------------------------------------------
     6. Camera Views & Presets
     ------------------------------------------------------------------------- */
  fitCameraToBounds() {
    if (!this.currentMesh) return;
    const box = new THREE.Box3().setFromObject(this.currentMesh);
    const center = box.getCenter(new THREE.Vector3());
    const size = box.getSize(new THREE.Vector3());
    const maxDim = Math.max(size.x, size.y, size.z, 50);

    const fov = this.perspCamera.fov * (Math.PI / 180);
    let cameraZ = Math.abs(maxDim / 2 / Math.tan(fov / 2)) * 1.8;

    this.perspCamera.position.set(center.x + cameraZ * 0.7, center.y + cameraZ * 0.6, center.z + cameraZ * 0.8);
    this.perspCamera.lookAt(center);

    this.controls.target.copy(center);
    this.controls.update();
  }

  resetCamera() {
    this.perspCamera.position.set(160, 140, 200);
    this.controls.target.set(0, 0, 0);
    this.controls.update();
  }

  toggleCameraMode() {
    this.isOrthographic = !this.isOrthographic;
    this.activeCamera = this.isOrthographic ? this.orthoCamera : this.perspCamera;
    this.controls.object = this.activeCamera;
    this.btnToggleCam.innerText = this.isOrthographic ? 'Orthographic' : 'Perspective';
    this.controls.update();
  }

  setCameraPreset(preset) {
    const dist = 220;
    const target = this.controls.target || new THREE.Vector3(0, 0, 0);
    switch (preset) {
      case 'iso':
        this.activeCamera.position.set(target.x + dist * 0.7, target.y + dist * 0.7, target.z + dist * 0.7);
        break;
      case 'front':
        this.activeCamera.position.set(target.x, target.y, target.z + dist);
        break;
      case 'back':
        this.activeCamera.position.set(target.x, target.y, target.z - dist);
        break;
      case 'left':
        this.activeCamera.position.set(target.x - dist, target.y, target.z);
        break;
      case 'right':
        this.activeCamera.position.set(target.x + dist, target.y, target.z);
        break;
      case 'top':
        this.activeCamera.position.set(target.x, target.y + dist, target.z + 0.001);
        break;
      case 'bottom':
        this.activeCamera.position.set(target.x, target.y - dist, target.z + 0.001);
        break;
    }
    this.activeCamera.lookAt(target);
    this.controls.update();
  }

  /* -------------------------------------------------------------------------
     7. Project & Version Management
     ------------------------------------------------------------------------- */
  async loadProjects(preferredProjectId = null, autoSelectLatest = true, targetVersionLabel = null) {
    try {
      const res = await fetch('/api/projects');
      if (res.ok) {
        this.projects = await res.json();
        this.renderProjectSelect();
        
        const targetId = preferredProjectId || (this.currentProject ? this.currentProject.project_id : (this.projects[0]?.project_id));
        if (targetId && autoSelectLatest) {
          await this.selectProject(targetId, targetVersionLabel);
        } else if (targetId) {
          this.currentProject = this.projects.find(p => p.project_id === targetId) || this.projects[0];
          if (this.currentProject) {
            this.expandedProjects.add(this.currentProject.project_id);
            this.projectSelect.value = this.currentProject.project_id;
            document.getElementById('propProjectName').innerText = this.currentProject.name;
            this.renderProjectTree();
          }
        }
      }
    } catch (e) {
      console.warn('Error loading projects:', e);
    }
  }

  renderProjectSelect() {
    this.projectSelect.innerHTML = '';
    this.projects.forEach(p => {
      const opt = document.createElement('option');
      opt.value = p.project_id;
      opt.innerText = p.name;
      this.projectSelect.appendChild(opt);
    });
  }

  async selectProject(projectId, targetVersionLabel = null) {
    this.currentProject = this.projects.find(p => p.project_id === projectId) || this.projects[0];
    if (!this.currentProject) return;

    this.expandedProjects.add(this.currentProject.project_id);
    this.projectSelect.value = this.currentProject.project_id;
    document.getElementById('propProjectName').innerText = this.currentProject.name;

    // Render Project Tree
    this.renderProjectTree();

    // Select targeted version or latest version of this project
    if (this.currentProject.versions && this.currentProject.versions.length > 0) {
      let targetVer = null;
      if (targetVersionLabel) {
        targetVer = this.currentProject.versions.find(v => v.version_label === targetVersionLabel);
      }
      if (!targetVer) {
        targetVer = this.currentProject.versions[this.currentProject.versions.length - 1];
      }
      this.selectVersion(targetVer);
    } else {
      this.emptyState.style.display = 'flex';
      this.versionBadge.innerText = 'v000';
    }
  }

  renderProjectTree() {
    if (this.projectCount) {
      this.projectCount.innerText = this.projects.length;
    }

    if (!this.projectTreeList) return;
    this.projectTreeList.innerHTML = '';

    if (!this.projects || this.projects.length === 0) {
      this.projectTreeList.innerHTML = '<div class="project-versions-empty">No projects found. Click + New to create one.</div>';
      return;
    }

    this.projects.forEach(p => {
      const isCurrent = this.currentProject && this.currentProject.project_id === p.project_id;
      const isExpanded = this.expandedProjects.has(p.project_id) || isCurrent;
      const versions = p.versions || [];

      const node = document.createElement('div');
      node.className = `project-tree-node ${isCurrent ? 'active-project' : ''}`;
      node.dataset.projectId = p.project_id;

      // Folder Header
      const header = document.createElement('div');
      header.className = 'project-folder-header';
      header.innerHTML = `
        <div class="folder-left">
          <span class="folder-chevron ${isExpanded ? 'expanded' : ''}">▶</span>
          <span class="folder-icon">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">
              <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>
            </svg>
          </span>
          <span class="folder-name" title="${p.name}">${p.name}</span>
        </div>
        <div class="folder-right">
          <span class="folder-badge" title="${versions.length} versions">${versions.length}</span>
        </div>
      `;

      // Versions Sublist Container
      const sublist = document.createElement('div');
      sublist.className = 'project-versions-sublist';
      sublist.style.display = isExpanded ? 'flex' : 'none';

      if (versions.length === 0) {
        sublist.innerHTML = '<div class="project-versions-empty">No design iterations yet</div>';
      } else {
        [...versions].reverse().forEach(v => {
          const isVersionActive = isCurrent && this.currentVersion && this.currentVersion.version_id === v.version_id;
          const vEl = document.createElement('div');
          vEl.className = `version-item ${isVersionActive ? 'active' : ''}`;
          vEl.dataset.versionId = v.version_id;
          vEl.innerHTML = `
            <div class="version-left">
              <span class="version-tag">${v.version_label}</span>
              <span class="version-prompt-text" title="${v.prompt || 'CAD Solid'}">${v.prompt || 'CAD Solid'}</span>
            </div>
            <span class="version-meta">${v.duration_ms ? (v.duration_ms / 1000).toFixed(1) + 's' : ''}</span>
          `;
          vEl.addEventListener('click', (e) => {
            e.stopPropagation();
            if (!isCurrent) {
              this.selectProject(p.project_id).then(() => {
                this.selectVersion(v);
              });
            } else {
              this.selectVersion(v);
            }
          });
          sublist.appendChild(vEl);
        });
      }

      header.addEventListener('click', () => {
        if (!isCurrent) {
          this.expandedProjects.add(p.project_id);
          this.selectProject(p.project_id);
        } else {
          // Toggle current project expansion
          if (this.expandedProjects.has(p.project_id)) {
            this.expandedProjects.delete(p.project_id);
            sublist.style.display = 'none';
            header.querySelector('.folder-chevron')?.classList.remove('expanded');
          } else {
            this.expandedProjects.add(p.project_id);
            sublist.style.display = 'flex';
            header.querySelector('.folder-chevron')?.classList.add('expanded');
          }
        }
      });

      node.appendChild(header);
      node.appendChild(sublist);
      this.projectTreeList.appendChild(node);
    });
  }

  selectVersion(version) {
    this.currentVersion = version;
    this.versionBadge.innerText = version.version_label;
    document.getElementById('propVersion').innerText = version.version_label;
    document.getElementById('propExplanation').innerText = version.prompt || (version.plan && version.plan.explanation) || '';
    document.getElementById('propGenTime').innerText = `${version.duration_ms || '--'} ms`;

    // Highlight active in version list across tree
    document.querySelectorAll('.project-versions-sublist .version-item').forEach(el => {
      const isTarget = el.dataset.versionId === version.version_id;
      el.classList.toggle('active', isTarget);
    });

    // Populate Inspector Geometry & Validation
    if (version.validation) {
      const v = version.validation;
      document.getElementById('geomVolume').innerText = `${v.volume_mm3.toLocaleString()} mm³`;
      document.getElementById('geomArea').innerText = `${(v.surface_area_mm2 || 0).toLocaleString()} mm²`;
      if (v.bounding_box) {
        document.getElementById('geomBBox').innerText = `${v.bounding_box.size_x} × ${v.bounding_box.size_y} × ${v.bounding_box.size_z} mm`;
        document.getElementById('geomMinBounds').innerText = `[${v.bounding_box.min_x}, ${v.bounding_box.min_y}, ${v.bounding_box.min_z}]`;
        document.getElementById('geomMaxBounds').innerText = `[${v.bounding_box.max_x}, ${v.bounding_box.max_y}, ${v.bounding_box.max_z}]`;
      }
      document.getElementById('geomFaceCount').innerText = v.face_count;
      document.getElementById('geomEdgeCount').innerText = v.edge_count;
      document.getElementById('geomVertexCount').innerText = v.vertex_count;
      document.getElementById('geomSolidCount').innerText = v.solid_count || 1;
      document.getElementById('valAuditMessage').innerText = v.message || 'Verification complete.';
    }

    // Populate Feature Tree & AI Assumptions
    if (version.plan) {
      document.getElementById('propTargetTool').innerText = version.plan.tool || 'inventor.create_box';
      const pParams = version.plan.parameters || {};
      const assumptionsEl = document.getElementById('propAssumptions');
      if (assumptionsEl) {
        const specDims = pParams.specified_dimensions || {};
        const assumpList = pParams.assumptions || [];
        if (assumpList.length > 0 || Object.keys(specDims).length > 0) {
          const specText = Object.keys(specDims).length
            ? `<div><strong>User-Specified:</strong> ${Object.entries(specDims).map(([k, v]) => `${k}=${v}`).join(', ')}</div>`
            : '<div><strong>User-Specified:</strong> None (provisional defaults used)</div>';
          const assumpHtml = assumpList.map(a => `<div>• ${a}</div>`).join('');
          assumptionsEl.innerHTML = specText + assumpHtml;
        } else {
          assumptionsEl.innerText = version.plan.explanation || 'Direct parametric specification.';
        }
      }

      const tree = document.getElementById('featureTreeList');
      tree.innerHTML = '';

      if (Array.isArray(pParams.feature_tree) && pParams.feature_tree.length > 0) {
        pParams.feature_tree.forEach((ft) => {
          const item = document.createElement('div');
          item.className = 'feature-item';
          item.innerHTML = `<span>${ft.name}</span><span class="version-meta">${ft.detail || ft.type || ''}</span>`;
          tree.appendChild(item);
          if (Array.isArray(ft.children)) {
            ft.children.forEach((ch) => {
              const sub = document.createElement('div');
              sub.className = 'feature-item';
              sub.style.paddingLeft = '18px';
              sub.style.opacity = '0.85';
              sub.innerHTML = `<span>└ ${ch}</span><span class="version-meta">Sub-feature</span>`;
              tree.appendChild(sub);
            });
          }
        });
      } else {
        // Base solid item
        const baseItem = document.createElement('div');
        baseItem.className = 'feature-item';
        baseItem.innerHTML = `
          <span style="display: flex; align-items: center; gap: 6px;">
            <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z"/></svg>
            Base Solid (${version.plan.shape_type})
          </span>
          <span class="version-meta">${version.plan.length_mm || 100}x${version.plan.width_mm || 60}x${version.plan.height_mm || 20}</span>
        `;
        tree.appendChild(baseItem);
      }

      // Hole features
      if (version.plan.holes && version.plan.holes.length > 0) {
        version.plan.holes.forEach((h, idx) => {
          const holeItem = document.createElement('div');
          holeItem.className = 'feature-item';
          holeItem.innerHTML = `
            <span style="display: flex; align-items: center; gap: 6px;">
              <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3"/></svg>
              Hole Feature #${idx + 1}
            </span>
            <span class="version-meta">Ø${h.diameter_mm}mm (${h.count || 1}x ${h.pattern_type})</span>
          `;
          tree.appendChild(holeItem);
        });
      }
    }

    // Update prompt placeholder
    if (version.prompt) {
      this.promptInput.placeholder = `Modify model (e.g. 'Increase hole diameter to 10 mm', 'Add 2 mm chamfer')...`;
    } else {
      this.promptInput.placeholder = `Describe your mechanical CAD design in natural language (e.g. dimensions, mounting holes, slots, shafts, brackets)...`;
    }

    // Populate FEA Stress Tab
    this.populateFEA(version.fea_result, version.fea_plot_url);

    // Load Zero-LLM Parametric Sliders
    this.loadVersionParameters(version);

    // Load 3D Model into Viewport (prefer STL for direct millimeter geometry)
    let modelUrl = (version.stl_url && !version.stl_url.includes('None'))
      ? version.stl_url
      : (version.glb_url || `/api/projects/${this.currentProject.project_id}/versions/${version.version_label}/files/model.stl`);
    const sep = modelUrl.includes('?') ? '&' : '?';
    this.loadModelFromURL(`${modelUrl}${sep}t=${Date.now()}`, modelUrl.endsWith('.stl') || modelUrl.includes('.stl'));
  }

  async loadVersionParameters(version) {
    const section = document.getElementById('parametricSection');
    const list = document.getElementById('parametricControlsList');
    const status = document.getElementById('parametricStatusText');
    if (!section || !list || !this.currentProject || !version) return;

    try {
      const res = await fetch(
        `/api/projects/${this.currentProject.project_id}/versions/${version.version_label}/parameters`
      );
      if (!res.ok) {
        section.style.display = 'none';
        return;
      }
      const data = await res.json();
      const params = data.parameters || [];
      if (params.length === 0) {
        section.style.display = 'none';
        list.innerHTML = '';
        return;
      }
      section.style.display = 'block';
      if (status) status.innerText = `${params.length} editable parameter(s) detected`;
      this.renderParametricControls(params);
    } catch (err) {
      section.style.display = 'none';
    }
  }

  renderParametricControls(params) {
    const list = document.getElementById('parametricControlsList');
    if (!list) return;
    list.innerHTML = '';
    this._paramValues = {};

    params.forEach(p => {
      this._paramValues[p.name] = p.value;

      const row = document.createElement('div');
      row.className = 'param-row';

      const header = document.createElement('div');
      header.className = 'param-header';
      header.innerHTML = `<span>${p.label}</span><span style="font-family: var(--font-mono); font-size: 10px; color: var(--text-muted);">${p.name}</span>`;

      const inputGroup = document.createElement('div');
      inputGroup.className = 'param-input-group';

      const slider = document.createElement('input');
      slider.type = 'range';
      slider.className = 'param-slider';
      slider.min = p.min_val;
      slider.max = p.max_val;
      slider.step = p.step;
      slider.value = p.value;

      const numInput = document.createElement('input');
      numInput.type = 'number';
      numInput.className = 'param-number';
      numInput.min = p.min_val;
      numInput.max = p.max_val;
      numInput.step = p.step;
      numInput.value = p.value;

      const unitSpan = document.createElement('span');
      unitSpan.className = 'param-unit';
      unitSpan.innerText = p.unit || '';

      const scheduleRebuild = (rawVal) => {
        const parsed = p.is_int ? parseInt(rawVal, 10) : parseFloat(rawVal);
        if (Number.isNaN(parsed)) return;
        this._paramValues[p.name] = parsed;
        if (this._paramDebounceTimer) clearTimeout(this._paramDebounceTimer);
        this._paramDebounceTimer = setTimeout(() => this.applyParametricUpdate(false), 300);
      };

      slider.addEventListener('input', (e) => {
        numInput.value = e.target.value;
        scheduleRebuild(e.target.value);
      });

      numInput.addEventListener('change', (e) => {
        const val = parseFloat(e.target.value);
        if (!Number.isNaN(val)) {
          if (val > parseFloat(slider.max)) slider.max = val * 1.5;
          if (val < parseFloat(slider.min)) slider.min = val;
          slider.value = val;
          scheduleRebuild(val);
        }
      });

      inputGroup.appendChild(slider);
      inputGroup.appendChild(numInput);
      inputGroup.appendChild(unitSpan);
      row.appendChild(header);
      row.appendChild(inputGroup);
      list.appendChild(row);
    });
  }

  async applyParametricUpdate(saveAsNewVersion = false) {
    if (!this.currentProject || !this.currentVersion || !this._paramValues) return;
    const status = document.getElementById('parametricStatusText');
    if (status) status.innerText = 'Rebuilding OpenCascade solid...';

    try {
      const res = await fetch(
        `/api/projects/${this.currentProject.project_id}/versions/${this.currentVersion.version_label}/parameters`,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            parameters: this._paramValues,
            save_as_new_version: saveAsNewVersion,
            session_id: this.sessionId
          })
        }
      );
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        if (status) status.innerText = err.detail || 'Parametric rebuild failed';
        return;
      }
      const data = await res.json();
      if (status) status.innerText = data.message || `Rebuilt in ${data.duration_ms} ms (0 LLM)`;

      if (saveAsNewVersion) {
        await this.loadProject(this.currentProject.project_id, data.version_label);
        this.showToast('success', 'Version Saved', data.message);
        return;
      }

      if (data.validation) {
        const v = data.validation;
        this.currentVersion.validation = v;
        document.getElementById('geomVolume').innerText = `${v.volume_mm3.toLocaleString()} mm³`;
        document.getElementById('geomArea').innerText = `${(v.surface_area_mm2 || 0).toLocaleString()} mm²`;
        if (v.bounding_box) {
          document.getElementById('geomBBox').innerText = `${v.bounding_box.size_x} × ${v.bounding_box.size_y} × ${v.bounding_box.size_z} mm`;
          document.getElementById('geomMinBounds').innerText = `[${v.bounding_box.min_x}, ${v.bounding_box.min_y}, ${v.bounding_box.min_z}]`;
          document.getElementById('geomMaxBounds').innerText = `[${v.bounding_box.max_x}, ${v.bounding_box.max_y}, ${v.bounding_box.max_z}]`;
        }
        document.getElementById('geomFaceCount').innerText = v.face_count;
        document.getElementById('geomEdgeCount').innerText = v.edge_count;
        document.getElementById('geomVertexCount').innerText = v.vertex_count;
        document.getElementById('geomSolidCount').innerText = v.solid_count || 1;
        document.getElementById('valAuditMessage').innerText = v.message || 'Verification complete.';
      }

      const modelUrl = (data.stl_url && !data.stl_url.includes('None')) ? data.stl_url : data.glb_url;
      if (modelUrl) {
        const sep = modelUrl.includes('?') ? '&' : '?';
        this.loadModelFromURL(`${modelUrl}${sep}t=${Date.now()}`, modelUrl.endsWith('.stl') || modelUrl.includes('.stl'));
      }
    } catch (err) {
      if (status) status.innerText = `Error: ${err.message}`;
    }
  }

  populateFEA(fea, plotUrl = null) {
    if (!fea) {
      const stressEl = document.getElementById('feaMaxStress');
      if (stressEl) stressEl.innerText = '-- MPa';
      const yieldEl = document.getElementById('feaYieldStrength');
      if (yieldEl) yieldEl.innerText = '-- MPa';
      const deflEl = document.getElementById('feaMaxDeflection');
      if (deflEl) deflEl.innerText = '-- mm';
      const ktEl = document.getElementById('feaKt');
      if (ktEl) ktEl.innerText = '--';
      const massEl = document.getElementById('feaMass');
      if (massEl) massEl.innerText = '-- kg';
      const fosEl = document.getElementById('feaFoS');
      if (fosEl) {
        fosEl.innerText = '--';
        fosEl.style.color = 'var(--accent-green)';
      }
      const recEl = document.getElementById('feaRecommendation');
      if (recEl) recEl.innerText = 'Awaiting structural FEA analysis...';
      const img = document.getElementById('feaPlotImg');
      if (img) img.style.display = 'none';
      const placeholder = document.getElementById('feaPlotPlaceholder');
      if (placeholder) placeholder.style.display = 'block';
      return;
    }

    const stressEl = document.getElementById('feaMaxStress');
    if (stressEl) stressEl.innerText = `${fea.von_mises_stress_mpa} MPa`;
    const yieldEl = document.getElementById('feaYieldStrength');
    if (yieldEl) yieldEl.innerText = `${fea.yield_strength_mpa} MPa`;
    const deflEl = document.getElementById('feaMaxDeflection');
    if (deflEl) deflEl.innerText = `${fea.max_deflection_mm} mm`;
    const ktEl = document.getElementById('feaKt');
    if (ktEl) ktEl.innerText = fea.stress_concentration_kt || '1.0';
    const massEl = document.getElementById('feaMass');
    if (massEl) massEl.innerText = `${fea.mass_kg} kg`;
    
    const fosEl = document.getElementById('feaFoS');
    if (fosEl) {
      fosEl.innerText = `${fea.factor_of_safety} (${fea.status})`;
      fosEl.style.color = fea.status_color || '#10b981';
    }

    const recEl = document.getElementById('feaRecommendation');
    if (recEl) recEl.innerText = fea.recommendation || '';

    const img = document.getElementById('feaPlotImg');
    const placeholder = document.getElementById('feaPlotPlaceholder');
    const pUrl = plotUrl || (this.currentProject && this.currentVersion ? `/api/projects/${this.currentProject.project_id}/versions/${this.currentVersion.version_label}/files/fea_stress_plot.png` : null);
    if (img && placeholder) {
      if (pUrl) {
        img.src = `${pUrl}?t=${Date.now()}`;
        img.style.display = 'block';
        placeholder.style.display = 'none';
      } else {
        img.style.display = 'none';
        placeholder.style.display = 'block';
      }
    }
  }

  async runCustomFEA() {
    if (!this.currentProject || !this.currentVersion) {
      alert('Please generate or select a CAD model first.');
      return;
    }

    const btn = document.getElementById('btnRunFEA');
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = 'Simulating FEA...';
    }

    const mat = document.getElementById('feaMaterialSelect').value;
    const loadN = parseFloat(document.getElementById('feaLoadInput').value) || 1000.0;
    const boundary = document.getElementById('feaBoundarySelect').value;

    try {
      const res = await fetch(`/api/projects/${this.currentProject.project_id}/versions/${this.currentVersion.version_label}/fea`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          material: mat,
          load_n: loadN,
          fixed_boundary: boundary,
          load_direction: [0, 0, -1]
        })
      });

      if (res.ok) {
        const data = await res.json();
        this.currentVersion.fea_result = data.fea;
        this.currentVersion.fea_plot_url = data.plot_url;
        this.populateFEA(data.fea, data.plot_url);
      } else {
        const err = await res.text();
        alert(`FEA simulation error: ${err}`);
      }
    } catch (e) {
      console.error('FEA error:', e);
      alert(`FEA error: ${e.message}`);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = `
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>
          <span>Run FEA Simulation</span>
        `;
      }
    }
  }

  /* -------------------------------------------------------------------------
     8. Text-to-CAD Generation & Modification Pipeline
     ------------------------------------------------------------------------- */
  async handleGenerate() {
    const promptText = this.promptInput.value.trim();
    if (!promptText) return;

    this.btnGenerate.disabled = true;
    this.generateBtnText.innerText = 'GENERATING...';

    this.updatePipelineStage('planning');

    const projectId = this.currentProject ? this.currentProject.project_id : 'proj_default';
    const payload = {
      prompt: promptText,
      project_id: projectId,
      session_id: this.sessionId,
      workstation_ip: localStorage.getItem('cad_workstation_ip') || '192.168.11.150',
      context: {
        previous_version: this.currentVersion ? this.currentVersion.version_label : null,
        previous_prompt: this.currentVersion ? this.currentVersion.prompt : null,
        previous_code: (this.currentVersion && this.currentVersion.plan) ? this.currentVersion.plan.python_script : null
      }
    };

    const startTime = performance.now();
    try {
      const res = await fetch(`/api/projects/${projectId}/versions`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });

      const data = await res.json();
      const totalDur = (performance.now() - startTime).toFixed(0);

      if (data.success) {
        this.updatePipelineStage('complete');
        document.getElementById('metricGemma').innerText = `${data.gemma_duration_ms || '--'} ms`;
        document.getElementById('metricBuild').innerText = `${data.cad_build_duration_ms || '--'} ms`;
        document.getElementById('metricTotal').innerText = `${totalDur} ms`;

        // Refresh project data and select new version
        await this.loadProjects(projectId, false);
        const p = this.projects.find(x => x.project_id === projectId);
        if (p && p.versions && p.versions.length > 0) {
          const latestVersion = p.versions[p.versions.length - 1];
          this.selectVersion(latestVersion);
        }

        if (data.inventor_file_path) {
          this.showToast('Autodesk Inventor', `Auto-pushed & opened in Inventor (${data.inventor_file_path})`, 'success');
        }

        this.promptInput.value = '';
        this.promptInput.style.height = '38px';
      } else {
        this.updatePipelineStage('error');
        alert(`CAD Generation Failed: ${data.message || 'Unknown error'}`);
      }
    } catch (e) {
      console.error('Generation request failed:', e);
      this.updatePipelineStage('error');
      alert(`Network error contacting CAD service: ${e}`);
    } finally {
      this.btnGenerate.disabled = false;
      this.generateBtnText.innerText = 'GENERATE CAD';
    }
  }

  updatePipelineStage(stage) {
    const stages = ['planning', 'generating', 'building', 'validating', 'exporting', 'complete'];
    const currentIdx = stages.indexOf(stage);

    document.querySelectorAll('.pipe-step').forEach(step => {
      const s = step.dataset.step;
      const idx = stages.indexOf(s);
      step.classList.remove('active', 'complete');
      if (idx < currentIdx) {
        step.classList.add('complete');
      } else if (idx === currentIdx) {
        step.classList.add('active');
      }
    });
  }

  /* -------------------------------------------------------------------------
     9. Actions, Files & Downloads
     ------------------------------------------------------------------------- */
  async createNewProject(name) {
    try {
      const res = await fetch('/api/projects', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ name: name })
      });
      if (res.ok) {
        const newProj = await res.json();
        await this.loadProjects();
        this.selectProject(newProj.project_id);
      }
    } catch (e) {
      console.error('Create project failed:', e);
    }
  }

  async duplicateProject() {
    if (!this.currentProject) return;
    const newName = `${this.currentProject.name} (Copy)`;
    await this.createNewProject(newName);
  }

  async restoreCurrentVersion() {
    if (!this.currentProject || !this.currentVersion) return;
    try {
      const res = await fetch(`/api/projects/${this.currentProject.project_id}/versions/${this.currentVersion.version_label}/restore`, {
        method: 'POST'
      });
      if (res.ok) {
        await this.loadProjects();
        const p = this.projects.find(x => x.project_id === this.currentProject.project_id);
        if (p && p.versions) {
          this.selectVersion(p.versions[p.versions.length - 1]);
        }
      }
    } catch (e) {
      console.error('Restore failed:', e);
    }
  }

  async deleteCurrentVersion() {
    if (!this.currentProject || !this.currentVersion) return;
    if (!confirm(`Delete version ${this.currentVersion.version_label}?`)) return;

    try {
      const res = await fetch(`/api/projects/${this.currentProject.project_id}/versions/${this.currentVersion.version_label}`, {
        method: 'DELETE'
      });
      if (res.ok) {
        await this.loadProjects();
        const p = this.projects.find(x => x.project_id === this.currentProject.project_id);
        if (p) this.selectProject(p.project_id);
      }
    } catch (e) {
      console.error('Delete failed:', e);
    }
  }

  async handleFileItemClick(fileName) {
    if (!this.currentProject || !this.currentVersion) return;
    const fileUrl = `/api/projects/${this.currentProject.project_id}/versions/${this.currentVersion.version_label}/files/${fileName}`;

    if (fileName.endsWith('.glb') || fileName.endsWith('.stl')) {
      this.loadModelFromURL(fileUrl, fileName.endsWith('.stl'));
    } else if (fileName.endsWith('.py') || fileName.endsWith('.json')) {
      try {
        const res = await fetch(fileUrl);
        const text = await res.text();
        document.getElementById('codeModalTitle').innerText = `${this.currentVersion.version_label} / ${fileName}`;
        document.getElementById('codeContent').innerText = text;
        this.openModal('codeModal');
      } catch (e) {
        console.error('File load error:', e);
      }
    } else if (fileName.endsWith('.step') || fileName.endsWith('.ipt') || fileName.endsWith('.iam')) {
      this.downloadCurrentFile(fileName);
    }
  }

  downloadCurrentFile(fileName) {
    if (!this.currentProject || !this.currentVersion) {
      alert('Please generate a CAD model first.');
      return;
    }
    const fileUrl = `/api/projects/${this.currentProject.project_id}/versions/${this.currentVersion.version_label}/files/${fileName}`;
    const link = document.createElement('a');
    link.href = fileUrl;
    link.download = `${this.currentProject.name.replace(/\s+/g, '_')}_${this.currentVersion.version_label}_${fileName}`;
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  }

  /* -------------------------------------------------------------------------
     10. Theme System
     ------------------------------------------------------------------------- */
  initTheme() {
    this.applyTheme(this.currentTheme);
  }

  applyTheme(theme) {
    this.currentTheme = theme;
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('cad_workbench_theme', theme);

    const btn = document.getElementById('themeToggleBtn');
    if (btn) {
      if (theme === 'dark') {
        btn.innerHTML = `
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="5"></circle>
            <line x1="12" y1="1" x2="12" y2="3"></line>
            <line x1="12" y1="21" x2="12" y2="23"></line>
            <line x1="4.22" y1="4.22" x2="5.64" y2="5.64"></line>
            <line x1="18.36" y1="18.36" x2="19.78" y2="19.78"></line>
            <line x1="1" y1="12" x2="3" y2="12"></line>
            <line x1="21" y1="12" x2="23" y2="12"></line>
            <line x1="4.22" y1="19.78" x2="5.64" y2="18.36"></line>
            <line x1="18.36" y1="5.64" x2="19.78" y2="4.22"></line>
          </svg>
        `;
      } else {
        btn.innerHTML = `
          <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path>
          </svg>
        `;
      }
    }

    if (this.gridHelper) {
      this.gridHelper.material.color.setHex(theme === 'dark' ? 0x3b82f6 : 0x0284c7);
    }
    if (this.edgeMaterial) {
      this.edgeMaterial.color.setHex(theme === 'dark' ? 0x1e293b : 0x0f172a);
    }
    if (this.cadMaterial) {
      this.cadMaterial.color.setHex(theme === 'dark' ? 0x94a3b8 : 0x64748b);
    }
  }

  /* -------------------------------------------------------------------------
     11. WebSocket Connection for Real-Time Logs & Status
     ------------------------------------------------------------------------- */
  initWebSocket() {
    const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    const wsUrl = `${protocol}//${window.location.host}/ws/${this.sessionId}`;
    
    try {
      this.ws = new WebSocket(wsUrl);
      this.ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data);
          if (msg.event === 'stage' && msg.data) {
            this.updatePipelineStage(msg.data.stage);
          }
        } catch (e) {}
      };
    } catch (e) {
      console.warn('WebSocket init notice:', e);
    }
  }

  /* -------------------------------------------------------------------------
     12. Modal Helpers & Render Loop
     ------------------------------------------------------------------------- */
  openModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.add('active');
  }

  closeModal(modalId) {
    const el = document.getElementById(modalId);
    if (el) el.classList.remove('active');
  }

  onWindowResize() {
    const width = this.viewportContainer.clientWidth;
    const height = this.viewportContainer.clientHeight;
    const aspect = width / height;

    this.perspCamera.aspect = aspect;
    this.perspCamera.updateProjectionMatrix();

    const d = 150;
    this.orthoCamera.left = -d * aspect;
    this.orthoCamera.right = d * aspect;
    this.orthoCamera.top = d;
    this.orthoCamera.bottom = -d;
    this.orthoCamera.updateProjectionMatrix();

    this.renderer.setSize(width, height);
  }

  /* -------------------------------------------------------------------------
     13. Autodesk Inventor Live Bridge Integration
     ------------------------------------------------------------------------- */
  showToast(title, message, type = 'info') {
    const container = document.getElementById('toastContainer');
    if (!container) return;

    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
      <div class="toast-header">
        <span>${title}</span>
        <button style="background:none;border:none;color:var(--text-muted);cursor:pointer;font-size:12px;" onclick="this.closest('.toast').remove()">&times;</button>
      </div>
      <div class="toast-body">${message}</div>
    `;
    container.appendChild(toast);

    setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(10px)';
      setTimeout(() => toast.remove(), 300);
    }, 5000);
  }

  async checkInventorStatus(showAlert = false) {
    const dot = document.getElementById('inventorStatusDot');
    const text = document.getElementById('inventorStatusText');
    const sideText = document.getElementById('sideInventorStatusText');
    const targetIp = localStorage.getItem('cad_workstation_ip') || '192.168.11.150';

    try {
      const res = await fetch(`/api/inventor/status?workstation_ip=${targetIp}`);
      if (res.ok) {
        const data = await res.json();
        if (data.online) {
          if (dot) {
            dot.style.backgroundColor = data.inventor_connected ? 'var(--accent-green)' : '#f59e0b';
          }
          if (text) {
            text.innerText = data.inventor_connected ? `Inventor Active (${targetIp})` : `Agent Ready (${targetIp})`;
          }
          if (sideText) {
            sideText.innerText = data.inventor_connected ? `Inventor Connected on ${targetIp}` : `Agent Online (Inventor idle) on ${targetIp}`;
            sideText.style.color = data.inventor_connected ? 'var(--accent-green)' : '#f59e0b';
          }
          if (showAlert) {
            this.showToast('Autodesk Inventor Bridge', `Connected to Workstation Agent on ${targetIp}:8001 (${data.inventor_version})`, 'success');
          }
          return;
        }
      }
    } catch (e) {
      console.debug('Inventor status check error:', e);
    }

    if (dot) dot.style.backgroundColor = 'var(--text-muted)';
    if (text) text.innerText = `Inventor Offline (${targetIp})`;
    if (sideText) {
      sideText.innerText = `Agent Offline on ${targetIp}:8001`;
      sideText.style.color = 'var(--text-muted)';
    }
    if (showAlert) {
      this.showToast('Autodesk Inventor Bridge', `Workstation agent on ${targetIp}:8001 is offline. Start run_inventor_agent.bat on the workstation.`, 'error');
    }
  }

  async openInInventor(createAssembly = false) {
    if (!this.currentProject || !this.currentVersion) {
      this.showToast('Autodesk Inventor', 'Please generate or select a CAD model first.', 'error');
      return;
    }

    const targetIp = localStorage.getItem('cad_workstation_ip') || '192.168.11.150';
    const typeLabel = createAssembly ? 'Assembly (.iam)' : 'Part (.ipt)';
    
    this.showToast('Autodesk Inventor', `Dispatching model to ${targetIp} as ${typeLabel}...`, 'info');

    try {
      const res = await fetch(`/api/projects/${this.currentProject.project_id}/versions/${this.currentVersion.version_label}/inventor`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          workstation_ip: targetIp,
          create_assembly: createAssembly,
          part_name: `${this.currentProject.project_id}_${this.currentVersion.version_label}`,
          bring_to_front: true
        })
      });

      const data = await res.json();
      if (data.success) {
        this.showToast('Opened in Autodesk Inventor', `${data.message}\nSaved: ${data.file_path || typeLabel}`, 'success');
        this.checkInventorStatus();
      } else {
        this.showToast('Inventor Dispatch Notice', data.message || 'Could not open in Inventor', 'error');
      }
    } catch (e) {
      console.error('Failed to dispatch to Inventor:', e);
      this.showToast('Inventor Dispatch Error', `Network failure contacting ${targetIp}:8001: ${e.message}`, 'error');
    }
  }

  animate() {
    requestAnimationFrame(this.animate);
    this.controls.update();
    this.renderer.render(this.scene, this.activeCamera);

    // Sync Orientation Gizmo rotation
    if (this.gizmoCamera && this.activeCamera) {
      this.gizmoCamera.position.copy(this.activeCamera.position);
      this.gizmoCamera.position.sub(this.controls.target);
      this.gizmoCamera.position.setLength(50);
      this.gizmoCamera.lookAt(0, 0, 0);
      this.gizmoRenderer.render(this.gizmoScene, this.gizmoCamera);
    }
  }
}

// Instantiate Workbench when DOM is ready
window.addEventListener('DOMContentLoaded', () => {
  window.cadWorkbench = new CADWorkbench();
  initInventorAndDrawingPanels(window.cadWorkbench);
});

function initInventorAndDrawingPanels(wb) {
  const comparePane = document.getElementById('drawingComparePane');
  const btnCompare = document.getElementById('btnCompareMode');
  const btnCloseCompare = document.getElementById('btnCloseCompare');
  const compareImg = document.getElementById('compareDrawingImg');
  const comparePlaceholder = document.getElementById('compareDrawingPlaceholder');

  const toggleCompare = (show) => {
    if (!comparePane) return;
    const isVisible = show !== undefined ? show : comparePane.style.display === 'none';
    comparePane.style.display = isVisible ? 'flex' : 'none';
    if (btnCompare) btnCompare.classList.toggle('active', isVisible);
  };

  if (btnCompare) btnCompare.addEventListener('click', () => toggleCompare());
  if (btnCloseCompare) btnCloseCompare.addEventListener('click', () => toggleCompare(false));

  // Attach Reference button switches to 2D Drawing tab
  const btnAttachRef = document.getElementById('btnAttachRef');
  if (btnAttachRef) {
    btnAttachRef.addEventListener('click', () => {
      const dwgTab = document.querySelector('.tab-btn[data-tab="drawing"]');
      if (dwgTab) dwgTab.click();
    });
  }

  // 2D Drawing Analysis & Reconstruction
  const btnAnalyze = document.getElementById('btnAnalyzeDrawing');
  if (btnAnalyze) {
    btnAnalyze.addEventListener('click', async () => {
      const fileInput = document.getElementById('drawingFileInput');
      const notesInput = document.getElementById('drawingNotesInput');
      if (!fileInput || !fileInput.files || !fileInput.files.length) {
        wb.showToast('2D Drawing Intelligence', 'Please select a .dxf, .png, .jpg, or .pdf drawing file.', 'error');
        return;
      }

      const formData = new FormData();
      formData.append('file', fileInput.files[0]);
      formData.append('project_id', wb.currentProject?.project_id || 'proj_default');
      if (notesInput && notesInput.value.trim()) {
        formData.append('extra_notes', notesInput.value.trim());
      }
      formData.append('session_id', wb.sessionId || 'global');

      btnAnalyze.disabled = true;
      btnAnalyze.innerText = 'Analyzing Drawing...';
      try {
        const res = await fetch('/api/drawings/analyze', { method: 'POST', body: formData });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Drawing analysis failed');

        const analysis = data.analysis || {};
        const dwgVal = data.drawing_validation || {};
        const summaryBox = document.getElementById('dwgSummaryBox');
        const featTreeEl = document.getElementById('dwgFeatureTree');
        const valReportEl = document.getElementById('dwgValidationReport');

        if (summaryBox) {
          summaryBox.innerHTML =
            `<strong>Views:</strong> ${(analysis.views || []).map(v => v.view_name).join(', ') || 'front'}<br>` +
            `<strong>Dimensions:</strong> ${(analysis.dimensions || []).length} detected<br>` +
            `<strong>Features:</strong> ${(analysis.features || []).length} extracted<br>` +
            `<strong>Explanation:</strong> ${analysis.explanation || ''}`;
        }
        if (featTreeEl) {
          featTreeEl.innerText = JSON.stringify(analysis.structured_plan?.feature_tree || [], null, 2);
        }
        if (valReportEl) {
          valReportEl.innerHTML =
            `<strong>Status:</strong> ${dwgVal.geometry_valid ? 'VALID SOLID' : 'CHECK REQUIRED'}<br>` +
            `<strong>Reconstructed:</strong> ${dwgVal.reconstructed_features}/${dwgVal.total_detected_features} features<br>` +
            `<strong>AI Heuristic Confidence:</strong> ${Math.round((dwgVal.heuristic_confidence_score || 0) * 100)}% (unverified)<br>` +
            `<strong>Missing:</strong> ${(dwgVal.missing_features || []).join('; ') || 'None'}<br>` +
            `<strong>Ambiguities:</strong> ${(dwgVal.uncertain_features || []).join('; ') || 'None'}`;
        }

        const previewUrl = data.preprocessed_preview_url || data.original_drawing_url;
        if (compareImg && previewUrl && /\.(png|jpg|jpeg)$/i.test(previewUrl)) {
          compareImg.src = previewUrl;
          compareImg.style.display = 'block';
          if (comparePlaceholder) comparePlaceholder.style.display = 'none';
          toggleCompare(true);
        }

        if (data.stl_url && wb.loadSTLFromUrl) {
          await wb.loadSTLFromUrl(data.stl_url);
        }
        if (wb.loadProjects) await wb.loadProjects();
        wb.showToast('2D-to-3D Reconstruction', `Created ${data.version_label} from drawing.`, 'success');
      } catch (err) {
        wb.showToast('Drawing Analysis Error', err.message, 'error');
      } finally {
        btnAnalyze.disabled = false;
        btnAnalyze.innerText = 'Analyze & Reconstruct 3D';
      }
    });
  }

  // Autodesk Inventor Panel Actions
  const refreshInventorPanel = async () => {
    const targetIp = localStorage.getItem('cad_workstation_ip') || '192.168.11.150';
    try {
      const [statusRes, logsRes] = await Promise.all([
        fetch(`/api/inventor/status?workstation_ip=${targetIp}`),
        fetch('/api/inventor/logs?limit=20'),
      ]);
      if (statusRes.ok) {
        const st = await statusRes.json();
        const connEl = document.getElementById('invPanelConn');
        const healthEl = document.getElementById('invPanelHealth');
        const verEl = document.getElementById('invPanelVersion');
        const docEl = document.getElementById('invPanelDoc');
        if (connEl) connEl.innerText = st.online ? `Online (${st.workstation_ip})` : 'Offline';
        if (healthEl) healthEl.innerText = st.inventor_connected ? 'Inventor Running' : (st.online ? 'Agent Idle' : 'Unreachable');
        if (verEl) verEl.innerText = st.inventor_version || '--';
        if (docEl) docEl.innerText = `${st.active_documents || 0} open doc(s)`;
      }
      if (logsRes.ok) {
        const lg = await logsRes.json();
        const logsEl = document.getElementById('invExecutionLogs');
        if (logsEl) {
          const lines = (lg.logs || []).map(l => `[${l.status}] ${l.operation}: ${l.detail}`);
          logsEl.innerText = lines.length ? lines.join('\n') : 'No execution logs yet.';
        }
      }
    } catch (e) {}
  };

  const runInvCmd = async (endpoint, payload) => {
    const targetIp = localStorage.getItem('cad_workstation_ip') || '192.168.11.150';
    try {
      const res = await fetch(endpoint, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ...payload, workstation_ip: targetIp }),
      });
      const data = await res.json();
      wb.showToast('Autodesk Inventor', data.message || 'Command executed', data.success ? 'success' : 'error');
      refreshInventorPanel();
    } catch (e) {
      wb.showToast('Inventor Error', e.message, 'error');
    }
  };

  const bindBtn = (id, fn) => {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', fn);
  };

  bindBtn('btnInvImportStep', () => wb.openInInventor(false));
  bindBtn('btnInvOpenDoc', () => wb.openInInventor(false));
  bindBtn('btnInvGenDrawing', () => runInvCmd('/api/inventor/generate-drawing', { sheet_size: 'A3', include_dimensions: true }));
  bindBtn('btnInvExportStep', () => runInvCmd('/api/inventor/export', { format: 'STEP' }));
  bindBtn('btnInvExportDxf', () => runInvCmd('/api/inventor/export', { format: 'DXF' }));
  bindBtn('btnInvExportPdf', () => runInvCmd('/api/inventor/export', { format: 'PDF' }));
  bindBtn('btnRefreshInvLogs', refreshInventorPanel);

  const invTabBtn = document.querySelector('.tab-btn[data-tab="inventor"]');
  if (invTabBtn) invTabBtn.addEventListener('click', refreshInventorPanel);
  refreshInventorPanel();

  // Undo / Redo Buttons
  const handleUndoRedo = async (action) => {
    const pid = wb.currentProject?.project_id;
    if (!pid) return;
    try {
      const res = await fetch(`/api/projects/${pid}/${action}`, { method: 'POST' });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `Nothing to ${action}`);
      if (data.version) {
        wb.selectVersion(data.version);
        if (data.version.stl_url && wb.loadSTLFromUrl) {
          await wb.loadSTLFromUrl(data.version.stl_url);
        }
        wb.showToast('Version History', `${action.toUpperCase()}: Restored ${data.version.version_label}`, 'success');
      }
    } catch (e) {
      wb.showToast('Version History', e.message, 'info');
    }
  };
  bindBtn('btnUndoVersion', () => handleUndoRedo('undo'));
  bindBtn('btnRedoVersion', () => handleUndoRedo('redo'));

  // Material Appearance Presets
  const matSelect = document.getElementById('materialPresetSelect');
  if (matSelect) {
    matSelect.addEventListener('change', () => {
      if (!wb.cadMaterial) return;
      const presets = {
        steel: { color: 0x64748b, metalness: 0.72, roughness: 0.35 },
        aluminum: { color: 0xcbd5e1, metalness: 0.85, roughness: 0.22 },
        stainless: { color: 0xe2e8f0, metalness: 0.92, roughness: 0.16 },
        painted: { color: 0x2563eb, metalness: 0.20, roughness: 0.45 },
      };
      const p = presets[matSelect.value] || presets.steel;
      wb.cadMaterial.color.setHex(p.color);
      if ('metalness' in wb.cadMaterial) wb.cadMaterial.metalness = p.metalness;
      if ('roughness' in wb.cadMaterial) wb.cadMaterial.roughness = p.roughness;
      wb.cadMaterial.needsUpdate = true;
    });
  }
}
